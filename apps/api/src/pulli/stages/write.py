import re
from collections.abc import Awaitable, Callable, Iterable

from pulli import hcl, ranges, wishes
from pulli.events import ModelUse
from pulli.intent import IntentSpec, Required
from pulli.jobs import Loss
from pulli.library import Library
from pulli.models.base import Model, Prompt, PromptTooLong
from pulli.patterns import Pattern
from pulli.plan import without_index
from pulli.prompting import CodeStream, ask, code_in, prompt, quoted, total, unused
from pulli.repair_rule import Problem
from pulli.stages import extend
from pulli.stages.fitting import corrected, fitted, own_settings, settings_beside
from pulli.stages.keeping import kept
from pulli.stages.restore import broken_blocks, put_back, restored
from pulli.stages.systems import with_system
from pulli.state import Round, RunState

NO_CODE = Problem(stage="model", summary="The answer held no complete Terraform block")
NOTHING_OPEN = Problem(stage="model", summary="The answer changed nothing that is open")
Show = Callable[[str], Awaitable[None]]


def _fenced(code: str) -> str:
    return f"```hcl\n{code.strip()}\n```"


def _as_data(code: str) -> str:
    return _fenced(hcl.without_comments(code).replace("```", ""))


def _keeps_access_logs(near: list[hcl.Block], address: str) -> bool:
    target = re.compile(rf"target_bucket\s*=\s*{re.escape(address)}(?![\w-])")
    return any(
        target.search(block.text) or ("logging.s3.amazonaws.com" in block.text and hcl.mentions(block, address))
        for block in near
    )


def _records(
    library: Library, places: dict[str, set[str]], benchmark: str, near: list[hcl.Block], address: str
) -> tuple[list[str], list[str]]:
    texts = {block.address: block.text for block in near}
    mine = texts.get(address, "")
    settings: dict[str, dict[str, dict[str, str]]] = {}
    patterns: dict[str, list[str]] = {}
    for slug, failing in places.items():
        beside = {
            place: settings_beside(
                library.controls[slug], library.settings_beside(slug, place.split(".")[0]), texts[place]
            )
            for place in failing & texts.keys() - {address}
        }
        if beside and failing == beside.keys() and all(beside.values()):
            for place, own in beside.items():
                settings.setdefault(place, {})[slug] = own
            continue
        pattern = library.snippet(slug, address.split(".")[-1], _keeps_access_logs(near, address))
        own = own_settings(library.controls[slug], pattern, address) if mine else None
        if own:
            settings.setdefault(address, {})[slug] = own
        else:
            patterns.setdefault(fitted(pattern, near, address), []).append(slug)
    for place, changes in settings.items():
        patterns[corrected(texts[place], changes.values())] = list(changes)
    found: list[str] = []
    for pattern, sharing in patterns.items():
        controls = [library.controls[slug] for slug in sharing]
        said = "\n".join(f"### CIS {item.numbers[benchmark]}: {item.title}\n{item.summary}" for item in controls)
        found.append(f"{said}\n{_as_data(pattern)}")
    return found, [block.address for pattern in patterns for block in hcl.blocks(pattern)]


def _described(intent: IntentSpec, part: Required) -> str:
    jobs = "; ".join(str(duty.job) for duty in intent.duties(part))
    return f"- {part.address}: {quoted(part.purpose)}." + (f" It must {jobs}." if jobs else "")


def _wanted(intent: IntentSpec) -> str:
    return "\n".join([*(_described(intent, part) for part in intent.resources), *(f"- {it}" for it in intent.declared)])


def _shown(patterns: Iterable[Pattern]) -> list[str]:
    return [f"### {item.title}\n{_fenced(item.text)}" for item in patterns if item.text]


def _numbers(library: Library, state: RunState, kinds: set[str]) -> str:
    controls = [library.controls[item.control] for item in state.records]
    return ", ".join(dict.fromkeys(item.numbers[state.benchmark] for item in controls if kinds & set(item.applies_to)))


def generation_prompt(library: Library, state: RunState, part: Required) -> Prompt:
    intent = state.intent
    assert intent is not None
    own = library.patterns.addresses(intent, part)
    met = _numbers(library, state, {address.split(".")[0] for address in own})
    example = library.patterns.example(intent, part)
    found = hcl.blocks(example)
    listed = "\n".join(f"{number}. {block.address}" for number, block in enumerate(found, 1))
    parts = [
        f"<request>\n{quoted(state.request)}\n</request>",
        f"The whole stack:\n{_wanted(intent)}",
        f"The part to write now:\n{_described(intent, part)}",
        f"A tested file for this part:\n{_fenced(example)}",
        *([f"It already meets CIS {met}. Add nothing for that."] if met else []),
        f"Return the whole file for this request. It has {len(found)} blocks:\n{listed}",
    ]
    return prompt("generate", "\n\n".join(parts))


def _to_fix(state: RunState, standing: Round) -> dict[str, list[str]]:
    problems: dict[str, list[str]] = {}
    if standing.judged is None:
        for item in standing.problems:
            where = f" (line {item.line})" if item.line else ""
            problems.setdefault(item.block or "", []).append(f"{item.summary}{where}. {item.detail}".strip())
        return problems
    names = {dot.id: dot for dot in state.dots or ()}
    for result in standing.judged.dots:
        if result.state == "open":
            dot = names[result.dot]
            failed = sorted({item.says or item.check for item in result.evidence if item.result != "pass"})
            texts = problems.setdefault(without_index(dot.resource), [])
            if (text := f"CIS {dot.number}, {dot.title}, is open: {'; '.join(failed)}.") not in texts:
                texts.append(text)
    for loss in standing.judged.losses:
        problems.setdefault(without_index(loss.resource), []).append(f"{loss.message}. It must {loss.does}.")
    return problems


def _places(standing: Round, resource: str) -> dict[str, set[str]]:
    assert standing.judged is not None
    found: dict[str, set[str]] = {}
    for result in standing.judged.dots:
        control, address = result.dot.split("@", 1)
        if result.state == "open" and without_index(address) == resource:
            failing = {without_index(item.resource) for item in result.evidence if item.result != "pass"}
            found.setdefault(control, set()).update(failing)
    return found


def _near(standing: Round, resource: str, failing: set[str]) -> list[hcl.Block]:
    assert standing.code is not None
    near = hcl.around(standing.code, resource)
    known = {block.address for block in near}
    return near + [block for block in hcl.blocks(standing.code) if block.address in failing - known]


def _patterns(library: Library, intent: IntentSpec) -> list[Pattern]:
    return [item for part in intent.resources for item in library.patterns.of(intent, part)]


def _absent(library: Library, intent: IntentSpec, code: str, wanted: Iterable[str] | None = None) -> list[Pattern]:
    present = {block.address for block in hcl.blocks(code)}
    named = None if wanted is None else set(wanted)
    found: list[Pattern] = []
    for item in _patterns(library, intent):
        known = [block for block in hcl.blocks(item.text) if block.address not in present]
        missing = [block for block in known if named is None or block.address in named]
        if missing:
            text = "\n\n".join(block.text for block in missing)
            found.append(Pattern(title=item.title, text=text))
    return found


def _invalid_parts(library: Library, state: RunState, to_fix: dict[str, list[str]]) -> list[str]:
    intent, standing = state.intent, state.standing
    assert intent is not None and standing.code is not None
    broken = broken_blocks(standing)
    problems = "Problems:\n" + "\n".join(f"- {text}" for texts in to_fix.values() for text in texts)
    every = "Return every block shown here, corrected. A block that you leave out is removed."
    if not broken:
        return [_as_data(standing.code), problems, f"Required resources:\n{_wanted(intent)}", every]
    addresses = {block.address for block in broken}
    useful = [
        Pattern(title=item.title, text="\n\n".join(block.text for block in found))
        for item in _patterns(library, intent)
        if (found := [block for block in hcl.blocks(item.text) if block.address in addresses])
    ]
    absent = _absent(library, intent, standing.code)
    known = {block.address for item in useful for block in hcl.blocks(item.text)}
    others = [block for block in broken if block.kind == "resource" and block.address not in known]
    kinds = dict.fromkeys(block.labels[0] for block in others)
    return [
        _as_data("\n\n".join(block.text for block in broken)),
        problems,
        *(["Patterns that are known to work:", *_shown(useful)] if useful else []),
        *(extend.described(library, state.request, kind) for kind in kinds),
        *(["These blocks are missing from the stack. Add them:", *_shown(absent)] if absent else []),
        every,
        "The other blocks of this stack are valid and stay as they are. Do not repeat them.",
    ]


def _duties_lost(library: Library, intent: IntentSpec, lost: tuple[Loss, ...]) -> list[str]:
    needed = {(loss.resource, loss.job) for loss in lost}
    titles = {
        f"To {duty.job}"
        for part in intent.resources
        for duty in intent.duties(part)
        if (duty.address, duty.job.kind) in needed
    }
    return _shown(item for item in _patterns(library, intent) if item.title in titles)


def repair_prompt(library: Library, state: RunState, most: int | None = None) -> Prompt:
    intent, standing = state.intent, state.standing
    assert intent is not None and standing.code is not None
    to_fix = _to_fix(state, standing)
    parts: list[str] = []
    expected: list[str] = []
    rejected = [reason.message for item in state.rounds if item.accepted is False for reason in item.reasons]
    if rejected:
        parts.append("Earlier repairs were rejected for these reasons:\n" + "\n".join(f"- {text}" for text in rejected))
    if standing.judged is None:
        parts += _invalid_parts(library, state, to_fix)
    else:
        for resource, texts in list(to_fix.items())[:most]:
            places = _places(standing, resource)
            near = _near(standing, resource, set[str]().union(*places.values()))
            shown = "\n\n".join(block.text for block in near)
            parts.append(f"## {resource}\n{_as_data(shown)}" if near else f"## {resource}")
            parts.append("Problems:\n" + "\n".join(f"- {text}" for text in texts))
            if near:
                records, addresses = _records(library, places, state.benchmark, near, resource)
                parts += records
                expected += addresses
        parts += _shown(_absent(library, intent, standing.code, to_fix))
        parts += _duties_lost(library, intent, standing.judged.losses)
        if expected and not standing.judged.losses:
            listed = "\n".join(f"{number}. {address}" for number, address in enumerate(dict.fromkeys(expected), 1))
            parts.append(f"Return these blocks, complete and corrected:\n{listed}")
    return prompt("repair", "\n\n".join(parts))


def _usable(answer: str) -> str:
    unwanted: list[hcl.Block] = []
    seen: set[tuple[str, str]] = set()
    for block in hcl.blocks(answer):
        if not block.closed or (block.address, block.text) in seen:
            unwanted.append(block)
        seen.add((block.address, block.text))
    return hcl.without(answer, unwanted)


async def _asked(model: Model, given: Prompt, show: Show) -> tuple[str, ModelUse]:
    stream = CodeStream()

    async def pass_on(text: str) -> None:
        await show(stream.take(text))

    finished, use = await ask(model, given, pass_on)
    return _usable(code_in(finished.text)), use


async def _repair(model: Model, library: Library, state: RunState, show: Show) -> tuple[str, ModelUse]:
    most = len(_to_fix(state, state.standing))
    while True:
        try:
            return await _asked(model, repair_prompt(library, state, most), show)
        except PromptTooLong:
            if most <= 1 or state.standing.judged is None:
                raise
            most //= 2


async def _first_draft(model: Model, library: Library, state: RunState, show: Show) -> tuple[str, ModelUse]:
    intent = state.intent
    assert intent is not None
    owners: dict[str, str] = {}
    for part in intent.resources:
        for address in library.patterns.addresses(intent, part):
            owners.setdefault(address, part.address)
    code, used = "", []
    for part in intent.resources:
        if code:
            await show("\n\n")
        if intent.was_added(part):
            answer = "\n\n".join(item.text for item in library.patterns.of(intent, part))
            await show(answer)
        else:
            answer, use = await _asked(model, generation_prompt(library, state, part), show)
            used.append(use)
        present = {block.address for block in hcl.blocks(code)}
        theirs = [
            block
            for block in hcl.blocks(answer)
            if block.address in present or owners.get(block.address, part.address) != part.address
        ]
        code = "\n\n".join(filter(None, [code.strip(), hcl.without(answer, theirs).strip()]))
    return ranges.settled(extend.with_room(code)) + "\n", total(used) if used else await unused(model)


def _as_if_accepted(state: RunState, item: Round) -> RunState:
    judged = item.judged and item.judged.model_copy(update={"dots": (*item.judged.dots, *item.newcomer_results)})
    rounds = [it.model_copy(update={"judged": judged, "accepted": True}) if it is item else it for it in state.rounds]
    dots = (*(state.dots or ()), *item.newcomers)
    earlier = [it if it.accepted is not False else it.model_copy(update={"reasons": ()}) for it in rounds]
    return state.model_copy(update={"rounds": earlier, "current": item.number, "dots": dots})


async def _extension(
    model: Model, library: Library, state: RunState, show: Show
) -> tuple[str, ModelUse, tuple[Problem, ...]]:
    pending = wishes.unmet(state.intent, state.standing.code or "", state.given_up)
    carried, failed = extend.carried(state), extend.tries(state)
    code = extend.ready(library, carried, pending)
    if code != carried:
        await show(code.removeprefix(carried.rstrip()))
    lacking = [wish for wish in extend.to_write(state) if not wishes.met(wish, code)]
    if lacking:
        answer, use = await _asked(model, extend.extension_prompt(library, state, code, lacking), show)
        written = extend.as_tested(library, code, extend.extended(code, answer, lacking), pending, state.request)
        code = extend.completed(library, state.standing.code or "", written)
        return (
            extend.finished(code, pending, state.request, state.standing.code or ""),
            use,
            () if hcl.blocks(answer) else (NO_CODE,),
        )
    if not failed or failed[-1].given_up:
        return code, await unused(model), ()
    if tested := extend.from_examples(library, state):
        await show(tested.removeprefix((state.standing.code or "").rstrip()))
        return extend.finished(tested, pending, state.request, state.standing.code or ""), await unused(model), ()
    seen = _as_if_accepted(state, failed[-1])
    answer, use = await _repair(model, library, seen, show)
    broken = {block.address for block in broken_blocks(failed[-1])} if failed[-1].judged is None else set[str]()
    code = extend.completed(library, state.standing.code or "", extend.mended(state, answer, broken))
    return (
        extend.finished(code, pending, state.request, state.standing.code or ""),
        use,
        () if hcl.blocks(answer) else (NO_CODE,),
    )


async def _whole(model: Model, library: Library, state: RunState, show: Show) -> tuple[str, ModelUse]:
    pending, wanted = wishes.of(state.intent), extend.to_write(state)
    answer, use = await _asked(model, extend.extension_prompt(library, state, "", wanted), show)
    written = extend.extended("", answer, wanted) or answer
    code = extend.completed(library, "", extend.as_tested(library, "", written, pending, state.request))
    return extend.finished(code, pending, state.request), use


async def write(
    model: Model, library: Library, state: RunState, show: Show
) -> tuple[str, ModelUse, tuple[Problem, ...]]:
    code, use, problems = await _written(model, library, state, show)
    if state.given is None:
        code = with_system(extend.with_lookups(library, code), state.request)
    return code, use, problems


async def _written(
    model: Model, library: Library, state: RunState, show: Show
) -> tuple[str, ModelUse, tuple[Problem, ...]]:
    assert state.intent is not None
    if state.last.adds:
        return await _extension(model, library, state, show)
    if state.last.number == 0 and not state.intent.resources:
        code, use = await _whole(model, library, state, show)
        return code, use, () if hcl.blocks(code) else (NO_CODE,)
    if state.last.number == 0:
        code, use = await _first_draft(model, library, state, show)
        return code, use, () if hcl.blocks(code) else (NO_CODE,)
    if (code := restored(library, state)) is not None:
        await show(put_back(state.standing.code or "", code))
        return code, await unused(model), ()
    answer, use = await _repair(model, library, state, show)
    problems = () if hcl.blocks(answer) else (NO_CODE,)
    standing = state.standing
    assert standing.code is not None
    changes = kept(library, state, answer)
    if standing.judged is not None:
        return hcl.splice(standing.code, changes), use, problems or (() if hcl.blocks(changes) else (NOTHING_OPEN,))
    broken = broken_blocks(standing)
    valid = hcl.without(standing.code, broken) if broken else ""
    if state.intent.read_from_plan and state.given is None:
        return extend.mended(state, answer, {block.address for block in broken}), use, problems
    return hcl.splice(valid, changes), use, problems
