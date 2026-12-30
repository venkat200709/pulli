from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pulli.accounts.audit import note
from pulli.accounts.roles import Seat
from pulli.live.events import StackChecked, StackExcepted, StackExceptionEnded
from pulli.live.rows import ExceptionRow, StackRow
from pulli.names import new_id
from pulli.shapes import Frozen
from pulli.store import RunRow, Store

LONGEST = timedelta(days=366)
SHOWN = 100
Phase = Literal["waiting", "approved", "declined", "ended"]


class NotOpen(Exception):
    pass


class AlreadyAsked(Exception):
    pass


class BadDate(Exception):
    pass


class OwnRequest(Exception):
    pass


class Settled(Exception):
    pass


class NotYours(Exception):
    pass


class Accepted(Frozen):
    id: str
    stack: str
    stack_name: str
    dot: str
    title: str
    resource: str
    reason: str
    owner: str
    expires: date
    asker: int
    asked_by: str
    asked_at: datetime
    phase: Phase
    decided_by: str | None
    decided_at: datetime | None
    answer: str | None
    ended_at: datetime | None
    ended_by: str | None


def today() -> date:
    return datetime.now(UTC).date()


def phase_of(row: ExceptionRow) -> Phase:
    if row.approved is None:
        return "ended" if row.ended_at else "waiting"
    if not row.approved:
        return "declined"
    return "ended" if row.ended_at or row.expires < today() else "approved"


def _shown(row: ExceptionRow, name: str) -> Accepted:
    given = {column: getattr(row, column) for column in Accepted.model_fields if hasattr(row, column)}
    return Accepted.model_validate({**given, "stack_name": name, "phase": phase_of(row)})


class Exceptions:
    def __init__(self, store: Store) -> None:
        self.store = store

    async def of_workspace(self, workspace: str) -> list[Accepted]:
        query = (
            select(ExceptionRow, StackRow.name)
            .join(StackRow, StackRow.id == ExceptionRow.stack)
            .join(RunRow, RunRow.id == StackRow.run)
            .where(RunRow.workspace == workspace, StackRow.removed_at.is_(None))
            .order_by(ExceptionRow.approved.is_not(None), ExceptionRow.asked_at.desc())
            .limit(SHOWN)
        )
        async with self.store.session() as session:
            return [_shown(row, name) for row, name in await session.execute(query)]

    async def of_stack(self, stack: str) -> list[Accepted]:
        query = select(ExceptionRow, StackRow.name).join(StackRow, StackRow.id == ExceptionRow.stack)
        async with self.store.session() as session:
            rows = await session.execute(query.where(StackRow.id == stack).order_by(ExceptionRow.asked_at.desc()))
            return [_shown(row, name) for row, name in rows]

    async def active(self, stacks: Sequence[str]) -> dict[str, dict[str, date]]:
        query = select(ExceptionRow).where(
            ExceptionRow.stack.in_(stacks),
            ExceptionRow.approved.is_(True),
            ExceptionRow.ended_at.is_(None),
            ExceptionRow.expires >= today(),
        )
        found: dict[str, dict[str, date]] = {}
        async with self.store.session() as session:
            for row in await session.scalars(query):
                found.setdefault(row.stack, {})[row.dot] = row.expires
        return found

    async def ask(
        self, seat: Seat, stack: StackRow, last: StackChecked, dot: str, reason: str, owner: str, expires: date
    ) -> str:
        if not today() < expires <= today() + LONGEST:
            raise BadDate
        named = next((item for item in last.dots if item.id == dot), None)
        if named is None or last.judged is None or dot not in last.judged.open_dots:
            raise NotOpen
        row = {
            "id": new_id(),
            "stack": stack.id,
            "dot": dot,
            "title": named.title,
            "resource": named.resource,
            "reason": reason,
            "owner": owner,
            "expires": expires,
            "asker": seat.person,
            "asked_by": seat.login,
        }
        async with self.store.session.begin() as session:
            fresh = insert(ExceptionRow).values(row).on_conflict_do_nothing().returning(ExceptionRow.id)
            asked = await session.scalar(fresh)
            if asked is None:
                raise AlreadyAsked
            told = {"resource": named.resource, "stack": stack.id, "owner": owner, "expires": expires.isoformat()}
            note(session, seat, "exception.asked", named.title, told)
        return asked

    async def _waiting(self, session: AsyncSession, exception: str) -> ExceptionRow:
        row = await session.get(ExceptionRow, exception, with_for_update=True)
        if row is None or row.ended_at:
            raise Settled
        return row

    async def decide(self, seat: Seat, exception: str, approve: bool, answer: str) -> None:
        async with self.store.session.begin() as session:
            row = await self._waiting(session, exception)
            if row.approved is not None:
                raise Settled
            if approve and (row.asker == seat.person or row.asked_by == seat.login):
                raise OwnRequest
            if approve and row.expires < today():
                raise BadDate
            row.approved, row.decider, row.decided_by = approve, seat.person, seat.login
            row.decided_at, row.answer = datetime.now(UTC), answer or None
            if not approve:
                row.ended_at, row.ended_by = row.decided_at, seat.login
            told = {"resource": row.resource, "stack": row.stack, "asked by": row.asked_by}
            note(session, seat, "exception.approved" if approve else "exception.declined", row.title, told)
            if approve:
                excepted = StackExcepted(
                    dot=row.dot,
                    title=row.title,
                    resource=row.resource,
                    owner=row.owner,
                    approved_by=seat.login,
                    expires=row.expires,
                )
                await self.store.write(session, row.stack, excepted)

    async def end(self, seat: Seat, exception: str) -> None:
        async with self.store.session.begin() as session:
            row = await self._waiting(session, exception)
            if row.asker != seat.person and not seat.may("review"):
                raise NotYours
            await self._ended(session, row, seat.login)
            note(session, seat, "exception.ended", row.title, {"resource": row.resource, "stack": row.stack})

    async def _ended(self, session: AsyncSession, row: ExceptionRow, who: str | None) -> None:
        row.ended_at, row.ended_by = datetime.now(UTC), who
        if row.approved:
            ended = StackExceptionEnded(dot=row.dot, title=row.title, resource=row.resource, ended_by=who)
            await self.store.write(session, row.stack, ended)

    async def run_out(self) -> list[tuple[str, str, str]]:
        over = select(ExceptionRow).where(ExceptionRow.ended_at.is_(None), ExceptionRow.expires < today())
        async with self.store.session.begin() as session:
            rows = list(await session.scalars(over.with_for_update(skip_locked=True)))
            for row in rows:
                await self._ended(session, row, None)
            return [(row.stack, row.title, row.resource) for row in rows if row.approved]
