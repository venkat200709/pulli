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
    "repaired": "Pulli after its repairs",
}
PROMPTS = {
    "held_out": "of our own, kept aside while Pulli was improved",
    "open": "of our own, used to improve Pulli",
    "iac_eval": "from the public IaC-Eval data set",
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
        f"{len(result.runs)} runs in [`benchmark/results/{result.name}`](benchmark/results/{result.name}/result.json):",
        "",
        "| | " + " | ".join(f"{group.cases} prompts {PROMPTS[group.group]}" for group in groups) + " |",
        "|---|" + "---|" * len(groups),
    ]
    for arm in ARMS:
        found = [next(item for item in group.arms if item.arm == arm) for group in groups]
        lines.append(f"| {WAYS[arm]} | " + " | ".join(_cell(item.passed) for item in found) + " |")
    return [*lines, ""]


def numbers(results: Sequence[Result]) -> str:
    if not results:
        return "The benchmark has not been run on this version.\n"
    return "\n".join(line for result in results for line in _table(result))


def with_numbers(text: str, results: Sequence[Result]) -> str:
    if not PLACE.search(text):
        raise ValueError("The README has no place for the numbers")
    return PLACE.sub(lambda found: found[1] + numbers(results) + found[2], text)


def write(path: Path, results: Sequence[Result]) -> None:
    path.write_text(with_numbers(path.read_text(), results))
