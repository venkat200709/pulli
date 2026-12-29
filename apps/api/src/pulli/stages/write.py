from collections.abc import Awaitable, Callable, Iterable

from pulli import hcl
from pulli.events import ModelUse
from pulli.intent import IntentSpec, Required
from pulli.jobs import Loss
from pulli.library import Library
from pulli.models.base import Model, Prompt
from pulli.plan import without_index
from pulli.prompting import ask, code_in, prompt, quoted
from pulli.repair_rule import Problem
from pulli.state import Round, RunState

CUT_OFF = Problem(stage="model", summary="The answer was cut off before the code ended")
NO_CODE = Problem(stage="model", summary="The answer held no Terraform")
Show = Callable[[str], Awaitable[None]]


def _fenced(code: str) -> str:
    return f"```hcl\n{code.strip()}\n```"


def _records(library: Library, slugs: Iterable[str], benchmark: str, name: str) -> list[str]:
    patterns: dict[str, list[str]] = {}
    for slug in slugs:
        patterns.setdefault(library.snippet(slug, name), []).append(slug)
    found: list[str] = []
    for pattern, sharing in patterns.items():
        controls = [library.controls[slug] for slug in sharing]
        said = "\n".join(f"### CIS {item.numbers[benchmark]}: {item.title}\n{item.summary}" for item in controls)
        found.append(f"{said}\n{_fenced(pattern)}")
    return found


def _described(intent: IntentSpec, resource: Required) -> str:
    jobs = "; ".join(str(job) for job in intent.jobs(resource))
    return f"- {resource.address}: {quoted(resource.purpose)}." + (f" It must {jobs}." if jobs else "")


def _job_patterns(library: Library, intent: IntentSpec, lost: tuple[Loss, ...] | None = None) -> list[str]:
    needed = {(loss.resource, loss.job) for loss in lost or ()}
    found: dict[str, str] = {}
    for resource in intent.resources:
        for job in intent.jobs(resource):
            if lost is not None and not needed & {(resource.address, job.kind), (resource.address, "exists")}:
                continue
            pattern = library.job_snippet(job.kind, resource.name)
            days = getattr(job, "days", None)
            pattern = pattern.replace("days = 30", f"days = {days}") if days else pattern
            found.setdefault(job.kind, f"### To {job}\n{_fenced(pattern)}")
    return list(found.values())


def generation_prompt(library: Library, state: RunState) -> Prompt:
    intent = state.intent
    assert intent is not None
    name = intent.resources[0].name
    parts = [
        f"<request>\n{quoted(state.request)}\n</request>",
        "Required resources:\n" + "\n".join(_described(intent, item) for item in intent.resources),
        "Controls that every bucket must meet, each with a pattern to follow:",
        *_records(library, (item.control for item in state.records), state.benchmark, name),
        *_job_patterns(library, intent),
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
            problems.setdefault(without_index(dot.resource), []).append(
                f"CIS {dot.number}, {dot.title}, is open: {'; '.join(failed)}."
            )
    for loss in standing.judged.losses:
        problems.setdefault(loss.resource, []).append(f"{loss.message}. It must {loss.does}.")
    return problems


def _unclosed(code: str) -> bool:
    return any(not item.closed for item in hcl.blocks(code))


def _broken_blocks(standing: Round) -> list[hcl.Block]:
    code = standing.code or ""
    if _unclosed(code):
        return []
    named = {
        (item.block or "").replace('"', "").removeprefix("resource ").replace(" ", ".") for item in standing.problems
    }
    lines = [item.line for item in standing.problems if item.line and not item.block]
    return [
        block
        for block in hcl.blocks(code)
        if block.address in named or any(block.line <= line <= block.last_line for line in lines)
    ]


def _near(standing: Round, resource: str) -> list[hcl.Block]:
    assert standing.code is not None and standing.judged is not None
    near = hcl.around(standing.code, resource)
    failing = {
        without_index(item.resource)
        for result in standing.judged.dots
        if result.dot.endswith(f"@{resource}")
        for item in result.evidence
        if item.result != "pass"
    }
    known = {block.address for block in near}
    return near + [block for block in hcl.blocks(standing.code) if block.address in failing - known]


def _invalid_parts(library: Library, state: RunState, to_fix: dict[str, list[str]]) -> list[str]:
    intent, standing = state.intent, state.standing
    assert intent is not None and standing.code is not None
    broken = _broken_blocks(standing)
    problems = "Problems:\n" + "\n".join(f"- {text}" for texts in to_fix.values() for text in texts)
    every = "Return every block shown here, corrected. A block that you leave out is removed."
    if not broken:
        required = "Required resources:\n" + "\n".join(_described(intent, item) for item in intent.resources)
        return [_fenced(standing.code), problems, required, every]
    name = intent.resources[0].name
    patterns = [
        *_records(library, (item.control for item in state.records), state.benchmark, name),
        *_job_patterns(library, intent),
    ]
    kinds = dict.fromkeys(block.address.split(".")[0] for block in broken if block.kind == "resource")
    fitting = ([text for text in patterns if f'resource "{kind}"' in text] for kind in kinds)
    useful = dict.fromkeys(min(texts, key=len) for texts in fitting if texts)
    return [
        _fenced("\n\n".join(block.text for block in broken)),
        problems,
        *(["Patterns that are known to work:", *useful] if useful else []),
        every,
        "The other blocks of this stack are valid and stay as they are. Do not repeat them.",
    ]


def repair_prompt(library: Library, state: RunState) -> Prompt:
    intent, standing = state.intent, state.standing
    assert intent is not None and standing.code is not None
    to_fix = _to_fix(state, standing)
    parts: list[str] = []
    if standing.judged is None:
        parts += _invalid_parts(library, state, to_fix)
    else:
        opened = set(standing.judged.open_dots)
        open_dots = {dot.id: dot.control for dot in state.dots or () if dot.id in opened}
        for resource, texts in to_fix.items():
            name = resource.split(".")[-1]
            near = "\n\n".join(block.text for block in _near(standing, resource))
            parts.append(f"## {resource}\n{_fenced(near)}" if near else f"## {resource}")
            parts.append("Problems:\n" + "\n".join(f"- {text}" for text in texts))
            slugs = [slug for dot, slug in open_dots.items() if dot.endswith(f"@{resource}")]
            parts += _records(library, slugs, state.benchmark, name)
        parts += _job_patterns(library, intent, standing.judged.losses)
    rejected = [reason.message for item in state.rounds if item.accepted is False for reason in item.reasons]
    if rejected:
        parts.append("Earlier repairs were rejected for these reasons:\n" + "\n".join(f"- {text}" for text in rejected))
    return prompt("repair", "\n\n".join(parts))


def tidy(code: str) -> str:
    ours = [item for item in hcl.blocks(code) if item.kind == "terraform" or item.address == "provider.aws"]
    return hcl.without(code, ours) if ours else code


async def write(
    model: Model, library: Library, state: RunState, show: Show
) -> tuple[str, ModelUse, tuple[Problem, ...]]:
    first = not state.rounds or state.last.number == 0
    given = generation_prompt(library, state) if first else repair_prompt(library, state)
    finished, use = await ask(model, given, show)
    answer = code_in(finished.text)
    problems = (CUT_OFF,) if finished.cut_off else () if hcl.blocks(answer) else (NO_CODE,)
    if first:
        return answer, use, problems
    standing = state.standing
    assert standing.code is not None
    if standing.judged is not None:
        return hcl.splice(standing.code, answer), use, problems
    broken = _broken_blocks(standing)
    kept = hcl.without(standing.code, broken) if broken else ""
    return hcl.splice(kept, answer), use, problems
