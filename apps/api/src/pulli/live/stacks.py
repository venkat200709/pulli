import json
from collections.abc import Mapping, Sequence
from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on, insert

from pulli.accounts.rows import WorkspaceRow
from pulli.dots import Dot
from pulli.library import Library
from pulli.live.events import (
    STACK_TYPES,
    StackChecked,
    StackEvent,
    StackPayload,
    StackRemoved,
    StackSaved,
    stack_payloads,
)
from pulli.live.rows import StackRow
from pulli.names import new_id
from pulli.plan import Plan, managed
from pulli.repair_rule import Judged
from pulli.shapes import Frozen
from pulli.state import RunState, fold
from pulli.store import EventRow, RunRow, Store

CHECKS = "checks"
TRY_AGAIN = timedelta(hours=1)
NAMES = {
    "terraform": "Terraform",
    "aws provider": "The AWS provider",
    "checkov": "Checkov",
    "conftest": "Conftest",
}


State = Literal["holds", "open", "unproven"]


class Standing(Frozen):
    states: tuple[State, ...]
    missing: int = 0
    valid: bool = True

    @property
    def closed(self) -> bool:
        return self.valid and not self.missing and "open" not in self.states


class Facts(Frozen):
    kinds: tuple[str, ...]
    engines: tuple[str, ...]
    controls: tuple[str, ...]


class NotSavable(Exception):
    pass


def facts_of(plan: Plan | None, dots: Sequence[Dot]) -> Facts:
    items = managed(plan) if plan else []
    engines = {item["values"].get("engine") for item in items if item["type"] == "aws_db_instance"}
    return Facts(
        kinds=tuple(sorted({item["type"] for item in items})),
        engines=tuple(sorted(name for name in engines if name)),
        controls=tuple(sorted({dot.control for dot in dots})),
    )


def standing_of(dots: Sequence[Dot], judged: Judged | None) -> Standing:
    states: dict[str, State] = {item.dot: item.state for item in judged.dots} if judged else {}
    return Standing(
        states=tuple(states.get(dot.id, "unproven") for dot in dots),
        missing=len(judged.losses) if judged else 0,
        valid=judged is not None,
    )


def with_checks(tools: Mapping[str, str], library: Library) -> dict[str, str]:
    return {**tools, CHECKS: library.rules}


def differences(before: Mapping[str, str], now: Mapping[str, str]) -> tuple[str, ...]:
    said = [
        f"{NAMES.get(name, name)} went from {before[name]} to {version}"
        for name, version in now.items()
        if name != CHECKS and before.get(name) and before[name] != version
    ]
    if before.get(CHECKS) != now.get(CHECKS):
        said.append(
            "Pulli changed how it maps checks to controls"
            if before.get(CHECKS)
            else "It was saved from a run made with an earlier library"
        )
    return tuple(said)


def _event(row: Any) -> StackEvent:
    return StackEvent(
        stack=row.log, seq=row.seq, at=row.at, payload=stack_payloads.validate_python(row.payload, extra="ignore")
    )


class Stacks:
    def __init__(self, store: Store, library: Library) -> None:
        self.store = store
        self.library = library

    async def run_of(self, run: str) -> RunState:
        return fold(run, (event.payload for event in await self.store.events(run)))

    async def _found(self, run: str, state: RunState) -> tuple[Plan, dict[str, str]]:
        item = state.standing
        plan, findings = [await self.store.fetch(run, digest or "") for digest in (item.plan, item.findings)]
        if plan is None or findings is None:
            raise NotSavable
        used = [
            event.payload.library for event in await self.store.events(run) if event.payload.type == "controls.found"
        ]
        rules = self.library.rules if used[-1:] == [self.library.version] else ""
        return json.loads(plan), {**json.loads(findings)["tools"], CHECKS: rules}

    async def save(self, run: str) -> str:
        if kept := await self.saved_as(run):
            return kept
        state = await self.run_of(run)
        if state.outcome not in {"closed", "open"} or not state.rounds or state.standing.judged is None:
            raise NotSavable
        plan, tools = await self._found(run, state)
        dots, judged, stack = state.dots or (), state.standing.judged, new_id()
        checked = StackChecked(because=("It was saved",), tools=tools, dots=dots, judged=judged)
        async with self.store.session.begin() as session:
            await self.store.open_log(session, stack, "stack")
            row = {
                "id": stack,
                "run": run,
                "name": state.request,
                "benchmark": state.benchmark,
                "standing": standing_of(dots, judged).model_dump(mode="json"),
                "facts": facts_of(plan, dots).model_dump(mode="json"),
                "tools": tools,
                "tried": {},
            }
            fresh = insert(StackRow).values(row).on_conflict_do_nothing().returning(StackRow.id)
            if await session.scalar(fresh) is None:
                await session.rollback()
            else:
                await self.store.write(session, stack, StackSaved(run=run, name=state.request))
                await self.store.write(session, stack, checked)
                return stack
        return await self.saved_as(run) or stack

    async def saved_as(self, run: str) -> str | None:
        async with self.store.session() as session:
            return await session.scalar(select(StackRow.id).where(StackRow.run == run, StackRow.removed_at.is_(None)))

    async def get(self, stack: str) -> StackRow | None:
        async with self.store.session() as session:
            return await session.scalar(select(StackRow).where(StackRow.id == stack, StackRow.removed_at.is_(None)))

    async def webhook(self, stack: str) -> str | None:
        query = select(WorkspaceRow.webhook).join(RunRow, RunRow.workspace == WorkspaceRow.id)
        async with self.store.session() as session:
            return await session.scalar(query.join(StackRow, StackRow.run == RunRow.id).where(StackRow.id == stack))

    async def come_from(self, stack: str, repository: str | None, folder: str | None) -> None:
        async with self.store.session.begin() as session:
            await session.execute(
                update(StackRow).where(StackRow.id == stack).values(repository=repository, folder=folder)
            )

    async def all(self, workspace: str | None = None) -> list[StackRow]:
        async with self.store.session() as session:
            standing = StackRow.standing
            broken = standing.contains({"valid": False}) | ~standing.contains({"missing": 0})
            closed = case((broken | standing["states"].contains(["open"]), 0), else_=1)
            query = select(StackRow).where(StackRow.removed_at.is_(None))
            if workspace:
                query = query.join(RunRow, RunRow.id == StackRow.run).where(RunRow.workspace == workspace)
            return list(await session.scalars(query.order_by(closed, StackRow.checked_at.desc()).limit(200)))

    async def log(self, stack: str, after: int = 0) -> list[StackEvent]:
        return [_event(row) for row in await self.store.rows(stack, after) if row.type in STACK_TYPES]

    async def newest(self, stacks: Sequence[str]) -> dict[str, StackPayload]:
        newest = distinct_on(EventRow.log)
        query = (
            select(EventRow)
            .ext(newest)
            .where(EventRow.log.in_(stacks), EventRow.type.in_(STACK_TYPES - {"stack.notified"}))
        )
        async with self.store.session() as session:
            rows = await session.scalars(query.order_by(EventRow.log, EventRow.seq.desc()))
            return {row.log: stack_payloads.validate_python(row.payload) for row in rows}

    async def add(self, stack: str, payload: StackPayload) -> None:
        async with self.store.session.begin() as session:
            await self.store.write(session, stack, payload)

    async def last_checked(self, stack: str) -> StackChecked:
        found = [event.payload for event in await self.log(stack) if isinstance(event.payload, StackChecked)]
        return found[-1]

    async def checked(self, stack: str, said: StackChecked, facts: Facts | None) -> None:
        async with self.store.session.begin() as session:
            await self.store.write(session, stack, said)
            row = await session.get_one(StackRow, stack)
            row.standing = standing_of(said.dots, said.judged).model_dump(mode="json")
            row.tools, row.tried, row.checked_at = said.tools, {}, func.now()
            if facts:
                row.facts = facts.model_dump(mode="json")

    async def outdated(self, tools: Mapping[str, str]) -> list[str]:
        waited = StackRow.tried_at < func.now() - TRY_AGAIN
        query = select(StackRow.id).where(
            StackRow.removed_at.is_(None), StackRow.tools != dict(tools), or_(StackRow.tried != dict(tools), waited)
        )
        async with self.store.session() as session:
            return list(await session.scalars(query))

    async def tried(self, stack: str, tools: Mapping[str, str]) -> None:
        async with self.store.session.begin() as session:
            await session.execute(
                update(StackRow).where(StackRow.id == stack).values(tried=dict(tools), tried_at=func.now())
            )

    async def remove(self, stack: str) -> None:
        async with self.store.session.begin() as session:
            row = await session.get(StackRow, stack, with_for_update=True)
            if row and row.removed_at is None:
                row.removed_at = func.now()
                await self.store.write(session, stack, StackRemoved())
