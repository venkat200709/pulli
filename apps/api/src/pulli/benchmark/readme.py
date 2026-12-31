import re
from collections.abc import Sequence
from pathlib import Path

from pulli.benchmark.numbers import Span
from pulli.benchmark.results import FIRST, GROUPS, NOW, Result
from pulli.benchmark.runs import ARMS, Arm

PLACE = re.compile(r"(<!-- numbers:start -->\n).*?(<!-- numbers:end -->)", re.DOTALL)
WAYS: dict[Arm, str] = {
    "plain": "The model alone",
    "told": "The model, told to follow CIS",
    "retrieved": "Pulli's first draft",
    "repaired": "What Pulli hands over",
}
PROMPTS = {
    "new_public": "from the public IaC-Eval data set, that nobody read before Pulli was measured",
    "open_public": "from the public IaC-Eval data set, used to improve Pulli",
    "open_own": "of our own, used to improve Pulli",
    "held_out": "of our own, kept aside while Pulli was improved",
    "open": "of our own, used to improve Pulli",
    "iac_eval": "from the public IaC-Eval data set",
}
SHORT = {
    "new_public": "public prompts nobody had read",
    "open_public": "public prompts used to improve Pulli",
    "open_own": "prompts of our own used to improve Pulli",
    "held_out": "prompts kept aside",
    "open": "prompts used to improve Pulli",
    "iac_eval": "public prompts",
}


def _cell(item: Span) -> str:
    return f"**{item.value * 100:.0f} %** ({item.low * 100:.0f} to {item.high * 100:.0f})"


def _often(count: int) -> str:
    return "once" if count == 1 else f"{count} times"


THINKING = {None: "", "off": ", asked not to think first", "low": ", asked to think only a little"}


def _table(result: Result) -> list[str]:
    groups = [group for name in GROUPS for group in result.groups if group.group == name]
    lines = [
        f"With `{result.model}`{THINKING[result.thinking]}, each prompt {_often(result.repeats)}, "
        f"finished on {result.finished}, "
        f"{len(result.runs)} runs in [`results/{result.name}`](results/{result.name}/result.json):",
        "",
        "| | " + " | ".join(f"{group.cases} prompts {PROMPTS[group.group]}" for group in groups) + " |",
        "|---|" + "---|" * len(groups),
    ]
    for arm in ARMS:
        found = [next(item for item in group.arms if item.arm == arm) for group in groups]
        lines.append(f"| {WAYS[arm]} | " + " | ".join(_cell(item.passed) for item in found) + " |")
    return [*lines, ""]


def tables(results: Sequence[Result]) -> str:
    return "\n".join(line for result in results for line in _table(result))


def _short(results: Sequence[Result], names: Sequence[str]) -> list[str]:
    cases = {group.group: group.cases for result in reversed(results) for group in result.groups}
    lines = [
        "| | " + " | ".join(f"{cases.get(name, 0)} {SHORT[name]}" for name in names) + " |",
        "|---|" + "---|" * len(names),
    ]
    for result in results:
        groups = {group.group: {arm.arm: arm.passed for arm in group.arms} for group in result.groups}
        for arm, name in (("plain", "`{}` alone"), ("repaired", "`{}` with Pulli")):
            cells = [_cell(groups[group][arm]) if group in groups else "not asked" for group in names]
            lines.append(f"| {name.format(result.model)} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def summary(results: Sequence[Result]) -> str:
    lines: list[str] = []
    for names in (NOW, FIRST):
        some = [result for result in results if any(group.group in names for group in result.groups)]
        if some and lines:
            lines += ["The first measurement, with an earlier Pulli and other prompts:", ""]
        if some:
            lines += _short(some, names)
    return "\n".join(lines)


def filled(text: str, numbers: str) -> str:
    if not PLACE.search(text):
        raise ValueError("There is no place for the numbers")
    return PLACE.sub(lambda found: found[1] + numbers + found[2], text)


def write(root: Path, results: Sequence[Result]) -> None:
    for name, numbers in (("README.md", summary(results)), ("benchmark/README.md", tables(results))):
        path = root / name
        path.write_text(filled(path.read_text(), numbers))
