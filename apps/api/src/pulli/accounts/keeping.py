import json
import zipfile
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from pulli.accounts.audit import note
from pulli.accounts.guests import KEPT, forget_quotas
from pulli.accounts.roles import HOME, Seat
from pulli.accounts.rows import AuditRow, FeedbackRow, MemberRow, PersonRow, SessionRow, WorkspaceRow
from pulli.live.rows import ExceptionRow, RepositoryRow, SourceRow, StackRow, WatchRow
from pulli.store import BlobRow, EventRow, LogRow, RunRow, Store

PULLI = "Pulli"
FAILED_JOBS_KEPT = timedelta(days=30)
UNUSED_SESSIONS_KEPT = timedelta(days=30)
FORGET_JOBS = text("""
    delete from procrastinate_jobs
    where status <> 'doing' and (lock = any(:names) or args->>'stack' = any(:names))
""")
OLD_JOBS = text("""
    delete from procrastinate_jobs job using (
        select job_id, max(at) as at from procrastinate_events group by job_id
    ) last
    where last.job_id = job.id and job.status not in ('todo', 'doing')
        and last.at < now() - make_interval(days => :days)
""")
READ_ME = """This is everything that Pulli keeps for this workspace.

workspace.json          its name, members, repositories, exceptions, feedback and settings
audit.jsonl             who approved, changed, exported and deleted what
runs/<id>/events.jsonl  every step of a run, in order, with the request and the code
runs/<id>/files/<sum>   plans, findings, reports and evidence, named by their SHA-256
stacks/<id>.jsonl       every check of a saved stack
watches/<id>.jsonl      every watch on the emulator
"""


class StillBusy(Exception):
    pass


async def _busy(session: AsyncSession, runs: Sequence[str]) -> bool:
    going = select(RunRow.id).where(RunRow.id.in_(runs), RunRow.status == "running").limit(1)
    watched = select(WatchRow.id).join(StackRow, StackRow.id == WatchRow.stack)
    watched = watched.where(StackRow.run.in_(runs), WatchRow.ended_at.is_(None)).limit(1)
    return bool(await session.scalar(going) or await session.scalar(watched))


async def _erase(session: AsyncSession, runs: Sequence[str]) -> None:
    stacks = list(await session.scalars(select(StackRow.id).where(StackRow.run.in_(runs))))
    watches = list(await session.scalars(select(WatchRow.id).where(WatchRow.stack.in_(stacks))))
    names = [*runs, *stacks, *watches]
    await session.execute(FORGET_JOBS, {"names": names})
    await session.execute(delete(LogRow).where(LogRow.id.in_(names)))


class Keeping:
    def __init__(self, store: Store) -> None:
        self.store = store

    async def delete_run(self, seat: Seat, run: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(select(RunRow.id).where(RunRow.id == run).with_for_update())
            if await _busy(session, [run]):
                raise StillBusy
            await _erase(session, [run])
            note(session, seat, "run.deleted", run)

    async def delete_workspace(self, seat: Seat) -> bool:
        async with self.store.session.begin() as session:
            here = await session.get_one(WorkspaceRow, seat.workspace, with_for_update=True)
            runs = list(await session.scalars(select(RunRow.id).where(RunRow.workspace == here.id)))
            if await _busy(session, runs):
                raise StillBusy
            await _erase(session, runs)
            hooks = select(func.concat("gate:", RepositoryRow.id)).where(RepositoryRow.workspace == here.id)
            await session.execute(delete(SourceRow).where(SourceRow.name.in_(hooks)))
            await session.execute(delete(RepositoryRow).where(RepositoryRow.workspace == here.id))
            note(session, seat, "workspace.emptied" if here.id == HOME else "workspace.deleted", here.name)
            here.webhook = here.keep_days = None
            if here.id == HOME:
                return False
            await session.delete(here)
            return True

    async def keep_for(self, seat: Seat, days: int | None) -> None:
        async with self.store.session.begin() as session:
            here = await session.get_one(WorkspaceRow, seat.workspace)
            if here.keep_days != days:
                note(session, seat, "workspace.keeps", here.name, {"before": here.keep_days, "days": days})
                here.keep_days = days

    async def tidy(self) -> int:
        async with self.store.session.begin() as session:
            unused = SessionRow.used_at < func.now() - UNUSED_SESSIONS_KEPT
            await session.execute(delete(SessionRow).where(unused))
            nowhere = PersonRow.id.not_in(select(MemberRow.person))
            await session.execute(delete(PersonRow).where(PersonRow.github.is_not(None), nowhere))
            await forget_quotas(session)
            await self._forget_guests(session)
            await session.execute(OLD_JOBS, {"days": FAILED_JOBS_KEPT.days})
            limits = await session.execute(
                select(WorkspaceRow.id, WorkspaceRow.keep_days).where(WorkspaceRow.keep_days.is_not(None))
            )
            total = 0
            for workspace, days in limits.all():
                total += await self._forget_old(session, workspace, days or 0)
            return total

    async def _forget_guests(self, session: AsyncSession) -> None:
        old = select(PersonRow.id).where(PersonRow.guest, PersonRow.created_at < func.now() - KEPT)
        theirs = select(MemberRow.workspace).where(MemberRow.person.in_(old))
        for workspace in list(await session.scalars(theirs)):
            runs = list(await session.scalars(select(RunRow.id).where(RunRow.workspace == workspace)))
            if await _busy(session, runs):
                continue
            await _erase(session, runs)
            guest = select(MemberRow.person).where(MemberRow.workspace == workspace)
            await session.execute(delete(PersonRow).where(PersonRow.guest, PersonRow.id.in_(guest)))
            await session.execute(delete(WorkspaceRow).where(WorkspaceRow.id == workspace))

    async def _forget_old(self, session: AsyncSession, workspace: str, days: int) -> int:
        saved = select(StackRow.run).where(StackRow.removed_at.is_(None))
        old = select(RunRow.id).where(
            RunRow.workspace == workspace,
            RunRow.status != "running",
            RunRow.created_at < func.now() - timedelta(days=days),
            RunRow.id.not_in(saved),
        )
        runs = list(await session.scalars(old))
        if runs:
            await _erase(session, runs)
            row = AuditRow(workspace=workspace, who=PULLI, action="runs.expired", subject=f"{len(runs)} runs")
            row.actor, row.details = None, {"days": days}
            session.add(row)
        return len(runs)


class _Pipe:
    def __init__(self) -> None:
        self.waiting, self.sent = bytearray(), 0

    def write(self, given: bytes) -> int:
        self.waiting += given
        self.sent += len(given)
        return len(given)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None

    def taken(self) -> bytes:
        found = bytes(self.waiting)
        self.waiting.clear()
        return found


def _plain(row: Any, *without: str) -> dict[str, Any]:
    return {item.key: getattr(row, item.key) for item in row.__table__.columns if item.key not in without}


def _line(given: dict[str, Any]) -> str:
    return json.dumps(given, ensure_ascii=False, default=str) + "\n"


class Export:
    def __init__(self, store: Store, workspace: str) -> None:
        self.store, self.workspace = store, workspace

    async def _all(self, kind: type[Any], where: ColumnElement[bool]) -> list[Any]:
        async with self.store.session() as session:
            return list(await session.scalars(select(kind).where(where)))

    async def _about(self) -> dict[str, Any]:
        runs = select(RunRow.id).where(RunRow.workspace == self.workspace)
        stacks = select(StackRow.id).where(StackRow.run.in_(runs))
        async with self.store.session() as session:
            here = await session.get_one(WorkspaceRow, self.workspace)
            people = await session.execute(
                select(PersonRow.login, PersonRow.name, MemberRow.role, MemberRow.added_at)
                .join(MemberRow, MemberRow.person == PersonRow.id)
                .where(MemberRow.workspace == self.workspace)
            )
            return {
                "workspace": _plain(here, "webhook"),
                "members": [dict(row) for row in people.mappings()],
                "repositories": [
                    _plain(row, "secret")
                    for row in await self._all(RepositoryRow, RepositoryRow.workspace == self.workspace)
                ],
                "stacks": [_plain(row) for row in await self._all(StackRow, StackRow.run.in_(runs))],
                "exceptions": [_plain(row) for row in await self._all(ExceptionRow, ExceptionRow.stack.in_(stacks))],
                "feedback": [_plain(row) for row in await self._all(FeedbackRow, FeedbackRow.run.in_(runs))],
            }

    async def _logs(self) -> AsyncIterator[tuple[str, str]]:
        runs = [row.id for row in await self._all(RunRow, RunRow.workspace == self.workspace)]
        stacks = [row.id for row in await self._all(StackRow, StackRow.run.in_(runs))]
        watches = [row.id for row in await self._all(WatchRow, WatchRow.stack.in_(stacks))]
        for run in runs:
            yield run, f"runs/{run}/events.jsonl"
        for kind, names in (("stacks", stacks), ("watches", watches)):
            for name in names:
                yield name, f"{kind}/{name}.jsonl"

    async def _digests(self, log: str) -> list[str]:
        async with self.store.session() as session:
            return list(await session.scalars(select(BlobRow.digest).where(BlobRow.log == log)))

    async def stream(self) -> AsyncIterator[bytes]:
        pipe = _Pipe()
        with zipfile.ZipFile(pipe, "w", zipfile.ZIP_DEFLATED) as kept:
            kept.writestr("READ-ME.txt", READ_ME)
            about = {"exported_at": datetime.now(UTC), **await self._about()}
            kept.writestr("workspace.json", json.dumps(about, ensure_ascii=False, indent=2, default=str))
            entries = await self._all(AuditRow, AuditRow.workspace == self.workspace)
            kept.writestr("audit.jsonl", "".join(_line(_plain(row)) for row in entries))
            async for log, path in self._logs():
                events = await self._all(EventRow, EventRow.log == log)
                kept.writestr(path, "".join(_line(_plain(row)) for row in sorted(events, key=lambda row: row.seq)))
                for digest in await self._digests(log):
                    kept.writestr(f"runs/{log}/files/{digest}", await self.store.fetch(log, digest) or b"")
                yield pipe.taken()
        yield pipe.taken()


async def set_webhook(store: Store, seat: Seat, url: str | None, host: str) -> None:
    async with store.session.begin() as session:
        await session.execute(update(WorkspaceRow).where(WorkspaceRow.id == seat.workspace).values(webhook=url))
        note(session, seat, "webhook.changed" if url else "webhook.removed", host)
