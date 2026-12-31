import re
from collections.abc import Sequence
from pathlib import Path

from pulli.benchmark.numbers import Span
from pulli.benchmark.results import GROUPS, Result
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
        f"With {_version(result)} and `{result.model}`{THINKING[result.thinking]}, "
        f"each prompt {_often(result.repeats)}, "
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


def _version(result: Result) -> str:
    return f"Pulli {result.pulli}" if result.pulli else "an earlier Pulli"


def _order(result: Result) -> tuple[int, ...]:
    return tuple(map(int, result.pulli.split("."))) if result.pulli else ()


def _asked(result: Result, group: str) -> frozenset[str]:
    return frozenset(case.id for case in result.cases if case.group == group)


def summary(results: Sequence[Result]) -> str:
    newest = max(results, key=lambda item: (_order(item), len(item.runs)))
    return "\n".join(_compared(results, item) for item in dict.fromkeys((newest.name, results[0].name)))


def _compared(results: Sequence[Result], name: str) -> str:
    chosen = next(item for item in results if item.name == name)
    names = [group.group for group in chosen.groups]
    lines = [
        "| | " + " | ".join(f"{group.cases} {SHORT[group.group]}" for group in chosen.groups) + " |",
        "|---|" + "---|" * len(names),
    ]
    rows: dict[str, dict[str, str]] = {}
    for arm in ("plain", "repaired"):
        for result in sorted(results, key=_order):
            way = "alone" if arm == "plain" else f"with {_version(result)}"
            for group in result.groups:
                if group.group in names and _asked(result, group.group) == _asked(chosen, group.group):
                    passed = next(item.passed for item in group.arms if item.arm == arm)
                    rows.setdefault(f"`{result.model}` {way}", {}).setdefault(group.group, _cell(passed))
    for way, row in rows.items():
        if names[0] in row:
            lines.append(f"| {way} | " + " | ".join(row.get(name, "not measured") for name in names) + " |")
    return "\n".join([*lines, ""])


def filled(text: str, numbers: str) -> str:
    if not PLACE.search(text):
        raise ValueError("There is no place for the numbers")
    return PLACE.sub(lambda found: found[1] + numbers + found[2], text)


def write(root: Path, results: Sequence[Result]) -> None:
    for name, numbers in (("README.md", summary(results)), ("benchmark/README.md", tables(results))):
        path = root / name
        path.write_text(filled(path.read_text(), numbers))
