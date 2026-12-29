from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence

import numpy as np

from pulli.benchmark.runs import ARMS, Arm, Attempt
from pulli.shapes import Frozen

DRAWS = 10_000
SEED = 2026
LOW, HIGH = 2.5, 97.5


class Span(Frozen):
    value: float
    low: float
    high: float


class ArmNumbers(Frozen):
    arm: Arm
    runs: int
    passed: Span
    valid: Span
    secure: Span
    intact: Span
    open_checks: float | None
    checks: float | None
    secrets: int
    cut_off: int
    output_tokens: float
    prompt_tokens: float
    model_seconds: float


class Difference(Frozen):
    better: Arm
    than: Arm
    points: Span
    cases_won: int
    cases_lost: int
    cases_tied: int


def _by_case(records: Iterable[Attempt], measure: Callable[[Attempt], float]) -> dict[str, float]:
    found: dict[str, list[float]] = defaultdict(list)
    for item in records:
        found[item.case].append(measure(item))
    return {name: sum(values) / len(values) for name, values in found.items()}


def share(values: Sequence[float]) -> Span:
    given = np.asarray(values, dtype=float)
    draws = np.random.default_rng(SEED).integers(0, len(given), size=(DRAWS, len(given)))
    low, high = np.percentile(given[draws].mean(axis=1), [LOW, HIGH])
    return Span(value=round(float(given.mean()), 4), low=round(float(low), 4), high=round(float(high), 4))


def _mean(values: Sequence[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _measured(records: Sequence[Attempt], measure: Callable[[Attempt], bool]) -> Span:
    return share(list(_by_case(records, lambda item: float(measure(item))).values()))


def arm_numbers(arm: Arm, records: Sequence[Attempt]) -> ArmNumbers:
    valid = [item.verdict for item in records if item.verdict.valid]
    return ArmNumbers(
        arm=arm,
        runs=len(records),
        passed=_measured(records, lambda item: item.passed),
        valid=_measured(records, lambda item: item.verdict.valid),
        secure=_measured(records, lambda item: item.verdict.secure),
        intact=_measured(records, lambda item: item.verdict.intact),
        open_checks=_mean([len(item.open) for item in valid]),
        checks=_mean([item.dots for item in valid]),
        secrets=sum(item.verdict.holds_a_secret for item in records),
        cut_off=sum(item.cut_off for item in records),
        output_tokens=_mean([item.output_tokens for item in records]) or 0,
        prompt_tokens=_mean([item.prompt_tokens for item in records]) or 0,
        model_seconds=_mean([item.model_seconds for item in records]) or 0,
    )


def difference(better: Arm, than: Arm, records: Sequence[Attempt]) -> Difference:
    ours = _by_case((item for item in records if item.arm == better), lambda item: float(item.passed))
    theirs = _by_case((item for item in records if item.arm == than), lambda item: float(item.passed))
    gaps = [ours[name] - theirs[name] for name in sorted(ours)]
    return Difference(
        better=better,
        than=than,
        points=share(gaps),
        cases_won=sum(gap > 0 for gap in gaps),
        cases_lost=sum(gap < 0 for gap in gaps),
        cases_tied=sum(gap == 0 for gap in gaps),
    )


def compared(records: Sequence[Attempt]) -> tuple[tuple[ArmNumbers, ...], tuple[Difference, ...]]:
    arms = tuple(arm_numbers(arm, [item for item in records if item.arm == arm]) for arm in ARMS)
    pairs: tuple[tuple[Arm, Arm], ...] = (
        ("told", "plain"),
        ("retrieved", "told"),
        ("repaired", "retrieved"),
        ("repaired", "told"),
        ("repaired", "plain"),
    )
    return arms, tuple(difference(better, than, records) for better, than in pairs)
