import re
from collections.abc import Awaitable, Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from pulli import hcl
from pulli.provider import Provider
from pulli.repair_rule import Problem
from pulli.screen import screen
from pulli.stages.keeping import items
from pulli.stages.validate import Corrected, Validated

ALWAYS = {
    "connection",
    "count",
    "depends_on",
    "dynamic",
    "for_each",
    "lifecycle",
    "provider",
    "provisioner",
    "timeouts",
}
ONE_OF = r"expected (?P<name>\S+) to be one of \[(.*?)\], got (\S+)"
RANGE = r"expected \S+ to be in the range \((-?\d+) - (-?\d+)\), got -?\d+"
LEAST, MOST = r"expected \S+ to be at least \((-?\d+)\)", r"expected \S+ to be at most \((-?\d+)\)"
HYPHENS = r"only lowercase alphanumeric characters and hyphens allowed"
NOT_A_REGION = r"doesn't look like AWS Region"
CONFLICT = r'"([\w.]+)": conflicts with '
NOT_WHOLE = ("Insufficient ", "Invalid combination", "Incorrect attribute value", "Missing required argument")
UNKNOWN = ("Unsupported argument", "Unsupported block type", "Attribute redefined", "Unconfigurable attribute")
WRONG_VALUE = r"^(?:expected |invalid value|only |\"[\w.]+\" |.*\bis an invalid\b)"
SWITCHED_OFF = {"NONE", "DISABLED", "OFF", "PLAINTEXT"}
CLOSE = 0.6
MOST_CORRECTIONS = 6
ONLY_POINTS = {"aws_iam_policy", "aws_iam_role_policy", "aws_iam_role_policy_attachment", "aws_volume_attachment"}
NAMED_BY = r"^(?:name|label|identifier|\w+_(?:name|identifier))$"
ROLES = r"(?:^|_)role(?:_arn)?$"


@dataclass(frozen=True)
class Place:
    name: str
    start: int
    end: int
    nested: bool
    shape: Any

    @property
    def needed(self) -> bool:
        return self.shape.startswith("!") if isinstance(self.shape, str) else bool(self.shape and self.shape[0])


Edit = tuple[int, int, str]


def _inside(code: str, start: int, end: int, shape: dict[str, Any]) -> list[Place]:
    text = code[start:end]
    if "\n" not in text or "{" not in text:
        return []
    return [
        Place(item.name, start + item.start, start + item.end, item.nested, shape.get(item.name))
        for item in items(text)
    ]


def _below(place: Place) -> dict[str, Any]:
    return place.shape[1] if isinstance(place.shape, list) else {}


def _trail(code: str, block: hcl.Block, shape: dict[str, Any], at: int) -> list[Place]:
    trail: list[Place] = []
    start, end = block.start, block.end
    while found := next((it for it in _inside(code, start, end, shape) if it.start <= at < it.end), None):
        trail.append(found)
        if not found.nested:
            break
        start, end, shape = found.start, found.end, _below(found)
    return trail


def _removed(code: str, place: Place) -> Edit:
    end = place.end + 1 if code[place.end : place.end + 1] == "\n" else place.end
    return place.start, end, ""


def _value(code: str, place: Place) -> tuple[int, int]:
    start = code.index("=", place.start) + 1
    while code[start] in " \t":
        start += 1
    return start, place.end


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def nearest(value: str, choices: Sequence[str]) -> str | None:
    wanted = _plain(value)
    held = [item for item in choices if (one := _plain(item)) and (one in wanted or wanted in one)]
    if wanted and held:
        return max(held, key=lambda item: SequenceMatcher(None, _plain(item), wanted).ratio())
    scores = {item: SequenceMatcher(None, _plain(item), wanted).ratio() for item in choices}
    best = max(scores, key=lambda item: scores[item], default=None)
    return best if best is not None and scores[best] >= CLOSE else None


def _gone(code: str, trail: list[Place]) -> Edit | None:
    return next((_removed(code, place) for place in reversed(trail) if place.shape and not place.needed), None)


def _chosen(code: str, trail: list[Place], found: re.Match[str]) -> Edit | None:
    place, choices, got = trail[-1], re.findall(r'"([^"]*)"', found[2]), found[3].strip('",;.')
    start, end = _value(code, place)
    text = code[start:end]
    instead = nearest(got, choices)
    if instead is None and text.startswith("[") and len(set(re.findall(r'"[^"]*"', text))) > 1:
        return start, end, re.sub(rf',\s*"{re.escape(got)}"|"{re.escape(got)}"\s*,?\s*', "", text)
    if instead is None and "encrypt" in place.name:
        instead = next((item for item in choices if item.upper() not in SWITCHED_OFF), None)
    if instead is None and (place.needed or _gone(code, trail) is None):
        instead = next(iter(choices), None)
    if instead is None:
        return _gone(code, trail)
    if f'"{got}"' not in text:
        return _gone(code, trail)
    return start, end, text.replace(f'"{got}"', f'"{instead}"')


def _roles(code: str, block: hcl.Block) -> list[str]:
    labels = [item.labels[1] for item in hcl.blocks(code) if item.labels[:1] == ("aws_iam_role",)]
    mine = [label for label in labels if label.startswith(block.labels[1])]
    return mine or labels


def _filled(code: str, block: hcl.Block, trail: list[Place], name: str) -> Edit | None:
    end = trail[-1].end if trail else block.end
    value = None
    if re.search(ROLES, name) and (roles := _roles(code, block)):
        value = f"aws_iam_role.{roles[-1]}.arn"
    elif name in {"name", block.labels[0].removeprefix("aws_").split("_", 1)[-1] + "_name"}:
        value = f'"{block.labels[1].replace("_", "-")}"'
    elif trail and re.search(NAMED_BY, name):
        value = f'"{trail[-1].name}"'
    if value is None:
        return _gone(code, trail)
    at = code.rindex("}", 0, end)
    return at, at, f"  {name} = {value}\n"


def _swapped(code: str, place: Place, problem: Problem) -> Edit | None:
    if "Did you mean to define a block of type" in problem.detail and not place.nested:
        start, end = _value(code, place)
        return (
            (start - len(code[place.start : start]), end, f"{place.name} {code[start:end]}")
            if code[start] == "{"
            else None
        )
    if "Did you mean to define argument" in problem.detail and place.nested:
        at = code.index("{", place.start)
        return at, at, "= "
    return None


def _whole_block(code: str, block: hcl.Block) -> Edit:
    return block.start, block.end + 1 if code[block.end : block.end + 1] == "\n" else block.end, ""


def _known_kind(provider: Provider, code: str, block: hcl.Block) -> Edit | None:
    kind, label = block.labels
    tail = kind.removeprefix("aws")
    found = min((item for item in provider.kinds if item.endswith(tail)), key=len, default=None)
    if found is None or any(item.labels[:1] == (found,) for item in hcl.blocks(code)):
        return _whole_block(code, block)
    return block.start, block.end, hcl.renamed(block.text, kind, label, label).replace(f'"{kind}"', f'"{found}"', 1)


def _pointed(code: str, block: hcl.Block, trail: list[Place], said: str) -> Edit | None:
    found = re.search(r'A managed resource "(\w+)" "([\w-]+)"', said)
    labels = [item.labels[1] for item in hcl.blocks(code) if found and item.labels[:1] == (found[1],)]
    if found and len(labels) == 1:
        return block.start, block.end, hcl.renamed(block.text, found[1], found[2], labels[0])
    if block.labels[0] in ONLY_POINTS:
        return _whole_block(code, block)
    return _gone(code, trail)


def _along(code: str, block: hcl.Block, shape: dict[str, Any], path: str) -> list[Place]:
    trail: list[Place] = []
    start, end = block.start, block.end
    for name, number in re.findall(r"([a-z_]\w*)(?:\.(\d+))?", path):
        same, at = [place for place in _inside(code, start, end, shape) if place.name == name], int(number or 0)
        if at >= len(same):
            break
        trail.append(same[at])
        start, end, shape = same[at].start, same[at].end, _below(same[at])
    return trail


def _spoken_of(code: str, block: hcl.Block, shape: dict[str, Any], said: str) -> Edit | None:
    if (path := re.search(r'"(\w+(?:\.\w+)+)"', said)) and (trail := _along(code, block, shape, path[1])):
        return _gone(code, trail)
    named = [(said.find(it.name), it) for it in _inside(code, block.start, block.end, shape) if it.name in said]
    trail = [min(named, key=lambda item: item[0])[1]] if named else []
    return _gone(code, trail)


def _with_the_value(code: str, start: int, end: int, shape: dict[str, Any], said: re.Match[str]) -> list[Place]:
    name, got = said["name"].rsplit(".", 1)[-1], said[3].strip('",;.')
    for place in _inside(code, start, end, shape):
        if place.nested and (trail := _with_the_value(code, place.start, place.end, _below(place), said)):
            return [place, *trail]
        if not place.nested and place.name == name and f'"{got}"' in code[slice(*_value(code, place))]:
            return [place]
    return []


def _edit(provider: Provider, code: str, problem: Problem, region: str, request: str) -> Edit | None:
    lines = code.split("\n")
    if problem.line is None or not 1 <= problem.line <= len(lines):
        return None
    block = next((it for it in hcl.blocks(code) if it.line <= problem.line <= it.last_line), None)
    if block is None or block.kind != "resource":
        return None
    if block.labels[0] not in provider.kinds:
        return _known_kind(provider, code, block) if problem.summary == "Invalid resource type" else None
    before = sum(len(line) + 1 for line in lines[: problem.line - 1])
    at = before + len(lines[problem.line - 1]) - len(lines[problem.line - 1].lstrip())
    shape = provider.kinds[block.labels[0]]
    trail = _trail(code, block, shape, at)
    said = f"{problem.summary} {problem.detail}"
    if (against := re.search(CONFLICT, said)) and (path := _along(code, block, shape, against[1])):
        return _gone(code, path[-1:])
    if missing := re.search(r'The argument "(\w+)" is required', said):
        return _filled(code, block, trail, missing[1])
    found = re.search(ONE_OF, said)
    trail = trail or (_with_the_value(code, block.start, block.end, shape, found) if found else [])
    if not trail:
        return _spoken_of(code, block, shape, problem.summary)
    place = trail[-1]
    if problem.summary.startswith(NOT_WHOLE):
        return _gone(code, trail)
    if problem.summary.startswith("Reference to undeclared"):
        return _pointed(code, block, trail, said)
    if problem.summary in UNKNOWN:
        return _swapped(code, place, problem) or _removed(code, place)
    if place.nested:
        return None
    if found:
        return _chosen(code, trail, found)
    start, end = _value(code, place)
    if found := re.search(RANGE, said):
        now = re.search(r"-?\d+", code[start:end])
        low, high = int(found[1]), int(found[2])
        return start, end, str(min(max(int(now[0]) if now else low, low), high))
    if found := re.search(LEAST, said) or re.search(MOST, said):
        return start, end, found[1]
    text = code[start:end].strip().strip('"')
    if re.search(HYPHENS, said):
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
        return None if slug == text else (start, end, f'"{slug}"')
    if re.search(NOT_A_REGION, said):
        return start, end, f'"{region}"'
    if re.search(WRONG_VALUE, problem.summary) and text.lower() not in request.lower():
        return _gone(code, trail)
    return None


def _apart(edits: list[Edit]) -> Iterator[Edit]:
    free = None
    for start, end, text in sorted(set(edits), key=lambda edit: (-edit[0], edit[1])):
        if free is None or end <= free:
            free = start
            yield start, end, text


def allowed(
    provider: Provider, code: str, problems: Sequence[Problem], region: str, request: str, known: Collection[str] = ()
) -> str | None:
    ours = [block for block in hcl.blocks(code) if block.address in known]
    edits = [
        edit
        for item in problems
        if not any(block.line <= (item.line or 0) <= block.last_line for block in ours)
        and (edit := _edit(provider, code, item, region, request))
    ]
    for start, end, text in _apart(edits):
        code = code[:start] + text + code[end:]
    return code if edits else None


def _wrong(code: str, start: int, end: int, shape: dict[str, Any], old: Collection[str] = ()) -> Iterator[Edit]:
    seen: set[str] = set()
    for place in _inside(code, start, end, shape):
        if place.name in ALWAYS or place.name in old or re.match(r"[ \t]*dynamic\b", code[place.start : place.end]):
            continue
        if place.name not in shape or (not place.nested and place.name in seen):
            yield _removed(code, place)
        elif place.nested and isinstance(place.shape, str):
            if not place.shape.removeprefix("!").startswith("map"):
                continue
            at = code.index("{", place.start)
            yield at, at, "= "
        elif place.nested:
            yield from _wrong(code, place.start, place.end, _below(place))
        elif isinstance(place.shape, list) and code[_value(code, place)[0]] == "{":
            yield place.start, _value(code, place)[0], f"{place.name} "
        seen.add(place.name)


def shaped(provider: Provider, code: str, known: Collection[str] = ()) -> str:
    edits: list[Edit] = []
    for block in hcl.blocks(code):
        if block.kind == "resource" and block.address not in known and block.labels[0] in provider.kinds:
            kind = block.labels[0]
            edits += _wrong(code, block.start, block.end, provider.kinds[kind], provider.old(kind))
    for start, end, text in _apart(edits):
        code = code[:start] + text + code[end:]
    return code


def _settings(code: str) -> dict[tuple[str, str], set[str]]:
    found: dict[tuple[str, str], set[str]] = {}
    for block in hcl.blocks(code):
        for line in block.text.split("\n")[1:]:
            if setting := re.match(r"\s*([a-z]\w*)\s*(?:=|\{)", line):
                found.setdefault((block.address, setting[1]), set()).add("".join(line.split()))
    return found


def changed(before: str, after: str) -> tuple[Corrected, ...]:
    old, new = _settings(before), _settings(after)
    return tuple(
        Corrected(address=address, setting=name, kept=(address, name) in new)
        for (address, name), lines in old.items()
        if lines - new.get((address, name), set())
    )


async def corrected(
    provider: Provider,
    code: str,
    known: Collection[str],
    request: str,
    region: str,
    attempt: Callable[[str], Awaitable[Validated]],
) -> Validated:
    now = shaped(provider, code, known)
    result = await attempt(now)
    seen = {now}
    for _ in range(MOST_CORRECTIONS):
        if not result.problems:
            break
        better = allowed(provider, now, result.problems, region, request, known)
        if better is None or better in seen or screen(better, True):
            break
        now = better
        seen.add(now)
        result = await attempt(now)
    return result.model_copy(update={"corrected": changed(code, result.code)})
