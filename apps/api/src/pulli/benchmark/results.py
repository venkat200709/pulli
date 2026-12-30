import json
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import Field

from pulli.benchmark.answers import Answers
from pulli.benchmark.cases import Case
from pulli.benchmark.numbers import ArmNumbers, Difference, compared
from pulli.benchmark.runs import ARMS, Arm, Attempt
from pulli.prompting import prompt
from pulli.shapes import Frozen, Options

NOW, FIRST = ("new_public", "open_public", "open_own"), ("held_out", "open", "iac_eval")
GROUPS = (*NOW, *FIRST)
WRITERS = ("plain", "told", "understand", "generate", "repair")


class Brief(Frozen):
    run: str
    case: str
    arm: Arm
    repeat: int
    passed: bool
    valid: bool
    open: int
    missing: int


class CaseView(Frozen):
    id: str
    group: str
    service: str
    request: str


class GroupNumbers(Frozen):
    group: str
    cases: int
    arms: tuple[ArmNumbers, ...]
    differences: tuple[Difference, ...]


class Rejection(Frozen):
    rule: str
    count: int


class Result(Frozen):
    name: str
    model: str
    digest: str | None
    finished: str
    repeats: int
    options: Options
    thinking: Literal["off", "low"] | None = Field(None, description="Set for a model that can think before it answers")
    pulli: str | None = Field(None, description="Which version of Pulli was measured. None is one before 0.7")
    library: str
    prompts: dict[str, str]
    machines: dict[str, int] = Field(description="Which processors wrote the answers, and how many each")
    source: str = Field(description="The commit with every question and answer, word for word")
    groups: tuple[GroupNumbers, ...]
    repairs: int
    repairs_rejected: tuple[Rejection, ...]
    cases: tuple[CaseView, ...]
    runs: tuple[Brief, ...]


def brief(item: Attempt) -> Brief:
    verdict = item.verdict
    return Brief(
        run=item.run,
        case=item.case,
        arm=item.arm,
        repeat=item.repeat,
        passed=item.passed,
        valid=verdict.valid,
        open=len(verdict.open),
        missing=len(verdict.missing) + len(verdict.failed_requirements),
    )


def grouped(records: Sequence[Attempt]) -> tuple[GroupNumbers, ...]:
    found: list[GroupNumbers] = []
    for group in GROUPS:
        some = [item for item in records if item.group == group]
        if {item.arm for item in some} == set(ARMS):
            arms, differences = compared(some)
            cases = len({item.case for item in some})
            found.append(GroupNumbers(group=group, cases=cases, arms=arms, differences=differences))
    return tuple(found)


def rejections(records: Iterable[Attempt]) -> tuple[int, tuple[Rejection, ...]]:
    turns = [turn for item in records if item.arm == "repaired" for turn in item.turns if turn.number]
    counts: dict[str, int] = {}
    for turn in turns:
        for rule in dict.fromkeys(turn.rules):
            counts[rule] = counts.get(rule, 0) + 1
    listed = tuple(Rejection(rule=rule, count=count) for rule, count in sorted(counts.items(), key=lambda it: -it[1]))
    return len(turns), listed


def views(cases: Iterable[Case]) -> tuple[CaseView, ...]:
    return tuple(CaseView(id=item.id, group=item.group, service=item.service, request=item.request) for item in cases)


class Incomplete(Exception):
    pass


def result(
    name: str,
    records: Sequence[Attempt],
    chosen: Iterable[Case],
    answers: Answers,
    options: Options,
    library: str,
    source: str,
    thinking: Literal["off", "low"] | None = None,
) -> Result:
    cases = views(chosen)
    repeats = max((item.repeat for item in records), default=0)
    wanted = {f"{case.id}-{turn}-{arm}" for case in cases for turn in range(1, repeats + 1) for arm in ARMS}
    if absent := sorted(wanted ^ {item.run for item in records}):
        raise Incomplete(f"{len(absent)} runs do not fit the plan, such as {absent[0]}")
    said = [answers.known[key] for key in {key for item in records for key in item.answers}]
    repairs, rejected = rejections(records)
    return Result(
        name=name,
        model=records[0].model,
        digest=records[0].digest,
        finished=datetime.now(UTC).date().isoformat(),
        repeats=repeats,
        options=options,
        thinking=thinking,
        pulli=version("pulli"),
        library=library,
        prompts={writer: prompt(writer, "").version for writer in WRITERS},
        machines=dict(Counter(item["machine"] for item in said).most_common()),
        source=source,
        groups=grouped(records),
        repairs=repairs,
        repairs_rejected=rejected,
        cases=cases,
        runs=tuple(map(brief, records)),
    )


def store(home: Path, result: Result, records: Sequence[Attempt]) -> None:
    place = home / result.name
    (place / "runs").mkdir(parents=True, exist_ok=True)
    (place / "result.json").write_text(result.model_dump_json(indent=1) + "\n")
    for case in result.cases:
        mine = [item.model_dump(mode="json") for item in records if item.case == case.id]
        text = ",\n".join(json.dumps(item, sort_keys=True) for item in mine)
        (place / "runs" / f"{case.id}.json").write_text(f"[\n{text}\n]\n")


def _most_runs_then_best(item: Result) -> tuple[int, float, str]:
    best = next((arm.passed.value for group in item.groups for arm in group.arms if arm.arm == "repaired"), 0.0)
    return -len(item.runs), -best, item.name


class Results:
    def __init__(self, home: Path) -> None:
        self.home = home
        found = [Result.model_validate_json(path.read_text()) for path in home.glob("*/result.json")]
        self.found = {item.name: item for item in sorted(found, key=_most_runs_then_best)}

    def run(self, name: str, run: str) -> Attempt | None:
        result = self.found.get(name)
        chosen = next((item for item in result.runs if item.run == run), None) if result else None
        if chosen is None:
            return None
        runs = json.loads((self.home / name / "runs" / f"{chosen.case}.json").read_text())
        return next((Attempt.model_validate(item) for item in runs if item["run"] == run), None)
