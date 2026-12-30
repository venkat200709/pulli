from collections.abc import Sequence
from typing import Any

from pulli.dots import Dot, newcomers
from pulli.intent import IntentSpec
from pulli.library import Library
from pulli.live.events import StackChecked, StackChecking, StackNotChecked
from pulli.live.rows import StackRow
from pulli.live.stacks import Facts, Stacks, differences, facts_of, with_checks
from pulli.plan import Plan
from pulli.repair_rule import Judged, Problem
from pulli.sandbox import Mode, OnStep, SandboxTimeout, SandboxUnavailable, Toolbox, ToolFault, quiet
from pulli.stages.check import Checked, check
from pulli.stages.validate import validate
from pulli.state import RunState

ASKED = "Somebody asked for it"


def _still_known(library: Library, benchmark: str, dots: Sequence[Dot]) -> tuple[Dot, ...]:
    known = {name for name, item in library.controls.items() if benchmark in item.numbers}
    return tuple(dot for dot in dots if dot.control in known)


def _open(judged: Judged | None) -> set[str]:
    return set(judged.open_dots) if judged else set()


def _holding(judged: Judged | None) -> set[str]:
    return {item.dot for item in judged.dots if item.state == "holds"} if judged else set()


def compared(
    before: StackChecked,
    because: tuple[str, ...],
    tools: dict[str, str],
    dots: tuple[Dot, ...],
    joined: tuple[Dot, ...],
    judged: Judged | None,
    problems: tuple[Problem, ...] = (),
) -> StackChecked:
    held, holds = _holding(before.judged), _holding(judged)
    return StackChecked(
        because=because,
        tools=tools,
        dots=(*dots, *joined),
        judged=judged,
        problems=problems,
        opened=tuple(sorted(_open(judged) & held)) + tuple(dot.id for dot in joined if dot.id in _open(judged)),
        closed=tuple(sorted(holds & _open(before.judged))),
        joined=tuple(dot.id for dot in joined),
        gone=tuple(dot.id for dot in before.dots if dot.id not in {item.id for item in dots}),
    )


def complete(result: Checked) -> Judged:
    return result.judged.model_copy(update={"dots": (*result.judged.dots, *result.newcomer_results)})


class Patient:
    def __init__(self, inner: Toolbox) -> None:
        self.inner = inner

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        try:
            return await self.inner.run(mode, given, on_step)
        except SandboxTimeout as error:
            raise SandboxUnavailable(str(error)) from error


class Recheck:
    def __init__(self, stacks: Stacks, sandbox: Toolbox) -> None:
        self.stacks = stacks
        self.library = stacks.library
        self.sandbox = sandbox
        self.patient = Patient(sandbox)

    async def _look(
        self, row: StackRow, state: RunState, intent: IntentSpec, before: StackChecked, because: tuple[str, ...]
    ) -> tuple[StackChecked, Facts | None]:
        code = state.standing.code or ""
        now = with_checks(await self.sandbox.tools(), self.library)
        dots = _still_known(self.library, row.benchmark, before.dots)
        valid = await validate(self.patient, intent.region, code, quiet)
        if valid.plan is None:
            return compared(before, because, now, dots, (), None, valid.problems), None
        plan: Plan = valid.plan
        result = await check(self.sandbox, self.library, row.benchmark, intent, dots, code, plan, quiet, state.baseline)
        joined = newcomers(self.library, row.benchmark, plan, dots)
        said = compared(before, because, with_checks(result.tools, self.library), dots, joined, complete(result))
        return said, facts_of(plan, said.dots)

    async def run(self, stack: str) -> StackChecked | None:
        row = await self.stacks.get(stack)
        if row is None:
            return None
        state, before = await self.stacks.run_of(row.run), await self.stacks.last_checked(stack)
        assert state.intent is not None
        now: dict[str, str] = {}
        try:
            now = with_checks(await self.sandbox.tools(), self.library)
            because = differences(row.tools, now) or (ASKED,)
            await self.stacks.add(stack, StackChecking(because=because))
            said, facts = await self._look(row, state, state.intent, before, because)
        except (ToolFault, SandboxTimeout, SandboxUnavailable) as error:
            await self.stacks.tried(stack, now)
            await self.stacks.add(
                stack,
                StackNotChecked(
                    message=str(error), next_step="What Pulli last found still stands. Check it again in a while."
                ),
            )
            return None
        await self.stacks.checked(stack, said, facts)
        return said
