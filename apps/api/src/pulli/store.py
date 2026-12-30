import hashlib
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar, Literal, Protocol

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Select,
    Text,
    func,
    or_,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from pulli import events as ev
from pulli.names import new_id

STATUS: dict[str, str] = {
    "run.created": "running",
    "intent.asked": "waiting",
    "intent.answered": "running",
    "intent.outside": "stopped",
    "run.failed": "failed",
    "run.finished": "finished",
}


Tell = Callable[[AsyncSession], None]


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSONB(),
        str: Text(),
        datetime: DateTime(timezone=True),
    }


class LogRow(Base):
    __tablename__ = "logs"

    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


def of_log() -> ForeignKey:
    return ForeignKey("logs.id", ondelete="CASCADE")


class RunRow(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(of_log(), primary_key=True)
    request: Mapped[str]
    benchmark: Mapped[str]
    parent: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="running")
    outcome: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    workspace: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), server_default="home")
    made_by: Mapped[int | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"))

    __table_args__ = (
        Index("runs_newest_first", created_at.desc()),
        Index("runs_of_workspace", workspace, created_at.desc()),
    )


class EventRow(Base):
    __tablename__ = "events"

    log: Mapped[str] = mapped_column(of_log(), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]
    payload: Mapped[dict[str, Any]]
    at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class BlobRow(Base):
    __tablename__ = "blobs"

    log: Mapped[str] = mapped_column(of_log(), primary_key=True)
    digest: Mapped[str] = mapped_column(primary_key=True)
    body: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ShareRow(Base):
    __tablename__ = "shares"
    __table_args__ = (
        ForeignKeyConstraint(["run"], ["runs.id"], ondelete="CASCADE"),
        Index("one_open_share", "run", unique=True, postgresql_where=text("ended_at is null")),
    )

    token: Mapped[str] = mapped_column(primary_key=True)
    run: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]


Found = Literal["closed", "open", "unfinished"]
CHOSEN = {
    "closed": RunRow.outcome == "closed",
    "open": RunRow.outcome.in_(["open", "invalid"]),
    "unfinished": RunRow.outcome.is_(None),
}
STATES = text("""
    select log as run, seq, type, (payload->>'round')::int as round, payload->>'accepted' = 'true' as accepted,
        coalesce(jsonb_array_length(payload->'dots'), 0) as dots,
        jsonb_path_query_array(payload, '$.judged.dots[*].state') as states,
        jsonb_path_query_array(payload, '$.newcomer_results[*].state') as joining,
        coalesce(jsonb_array_length(payload #> '{judged,losses}'), 0) as missing
    from events
    where log = any(:runs) and type in ('controls.found', 'code.checked', 'round.settled', 'dots.joined')
    order by log, seq
""")


@dataclass
class Standing:
    states: list[str]
    missing: int = 0
    round: int = 0


class OutOfDate(Exception):
    pass


class Said(Protocol):
    @property
    def type(self) -> str: ...

    def model_dump(self, *, mode: str) -> dict[str, Any]: ...


def _event(row: EventRow) -> ev.Event:
    return ev.Event(
        run=row.log, seq=row.seq, at=row.at, payload=ev.payloads.validate_python(row.payload, extra="ignore")
    )


class Store:
    def __init__(self, url: str) -> None:
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)

    async def close(self) -> None:
        await self.engine.dispose()

    async def create(self, created: ev.RunCreated, workspace: str = "home", made_by: int | None = None) -> str:
        run = new_id()
        async with self.session.begin() as session:
            await self.open_log(session, run, "run")
            session.add(
                RunRow(
                    id=run,
                    request=created.request,
                    benchmark=created.benchmark,
                    parent=created.parent,
                    workspace=workspace,
                    made_by=made_by,
                )
            )
            await session.flush()
            await self._append(session, run, created)
        return run

    async def open_log(self, session: AsyncSession, log: str, kind: str) -> None:
        session.add(LogRow(id=log, kind=kind))
        await session.flush()

    async def rows(self, log: str, after: int = 0) -> list[EventRow]:
        async with self.session() as session:
            found = select(EventRow).where(EventRow.log == log, EventRow.seq > after).order_by(EventRow.seq)
            return list(await session.scalars(found))

    async def write(self, session: AsyncSession, log: str, payload: Said, after: int | None = None) -> EventRow:
        await session.execute(select(LogRow.id).where(LogRow.id == log).with_for_update())
        last = await session.scalar(select(func.max(EventRow.seq)).where(EventRow.log == log))
        if after is not None and last != after:
            raise OutOfDate(log)
        row = EventRow(log=log, seq=(last or 0) + 1, type=payload.type, payload=payload.model_dump(mode="json"))
        session.add(row)
        await session.flush()
        await session.refresh(row, ["at"])
        return row

    async def run(self, run: str) -> RunRow | None:
        async with self.session() as session:
            return await session.get(RunRow, run)

    async def events(self, run: str, after: int = 0) -> list[ev.Event]:
        return [_event(row) for row in await self.rows(run, after) if row.type in ev.TYPES]

    async def _append(self, session: AsyncSession, run: str, payload: ev.Payload, after: int | None = None) -> ev.Event:
        row = await self.write(session, run, payload, after)
        if status := STATUS.get(payload.type):
            changed = await session.get_one(RunRow, run)
            changed.status = status
            if isinstance(payload, ev.RunFinished):
                changed.outcome = payload.outcome
        return _event(row)

    async def append(self, run: str, payload: ev.Payload, after: int | None = None) -> ev.Event:
        async with self.session.begin() as session:
            return await self._append(session, run, payload, after)

    async def keep(self, run: str, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()
        async with self.session.begin() as session:
            await session.execute(insert(BlobRow).values(log=run, digest=digest, body=body).on_conflict_do_nothing())
        return digest

    async def fetch(self, run: str, digest: str) -> bytes | None:
        async with self.session() as session:
            row = await session.get(BlobRow, (run, digest))
            return row.body if row else None

    async def runs(
        self, workspace: str, words: Sequence[str], found: Found | None, before: str | None, limit: int
    ) -> list[RunRow]:
        newest = (RunRow.created_at.desc(), RunRow.id.desc())
        query = select(RunRow).where(RunRow.workspace == workspace).order_by(*newest).limit(limit)
        for word in words:
            query = query.where(or_(RunRow.request.icontains(word, autoescape=True), RunRow.id == word.lower()))
        if found:
            query = query.where(CHOSEN[found])
        if before:
            last = select(RunRow.created_at, RunRow.id).where(RunRow.id == before).subquery()
            query = query.join(last, tuple_(RunRow.created_at, RunRow.id) < tuple_(last.c.created_at, last.c.id))
        async with self.session() as session:
            return list(await session.scalars(query))

    async def standings(self, runs: Sequence[str]) -> dict[str, Standing]:
        found: dict[str, Standing] = {}
        rounds: dict[tuple[str, int], Standing] = {}
        async with self.session() as session:
            rows = (await session.execute(STATES, {"runs": list(runs)})).all()
        for row in rows:
            here = (row.run, row.round or 0)
            if row.type == "controls.found":
                found[row.run] = Standing(["unproven"] * row.dots)
            elif row.type == "code.checked":
                rounds[here] = Standing([*row.states, *row.joining], row.missing, here[1])
            elif row.type == "round.settled" and row.accepted and here in rounds:
                found[row.run] = rounds[here]
        return found

    async def share(self, run: str, tell: Tell) -> str:
        async with self.session.begin() as session:
            fresh = await session.scalar(
                insert(ShareRow)
                .values(token=secrets.token_urlsafe(24), run=run)
                .on_conflict_do_nothing(index_elements=["run"], index_where=text("ended_at is null"))
                .returning(ShareRow.token)
            )
            if fresh:
                tell(session)
            return await session.scalar(self._open_share(run)) or ""

    def _open_share(self, run: str) -> Select[str]:
        return select(ShareRow.token).where(ShareRow.run == run, ShareRow.ended_at.is_(None))

    async def shared_as(self, run: str) -> str | None:
        async with self.session() as session:
            return await session.scalar(self._open_share(run))

    async def unshare(self, run: str, tell: Tell) -> None:
        ending = update(ShareRow).where(ShareRow.run == run, ShareRow.ended_at.is_(None)).values(ended_at=func.now())
        async with self.session.begin() as session:
            if await session.scalar(ending.returning(ShareRow.token)):
                tell(session)

    async def shared(self, token: str) -> str | None:
        async with self.session() as session:
            return await session.scalar(
                select(ShareRow.run).where(ShareRow.token == token, ShareRow.ended_at.is_(None))
            )

    async def ready(self) -> bool:
        async with self.session() as session:
            return await session.scalar(text("select 1")) == 1


class PostgresJournal:
    def __init__(self, store: Store, run: str) -> None:
        self.store = store
        self.run = run

    async def events(self) -> list[ev.Event]:
        return await self.store.events(self.run)

    async def append(self, payload: ev.Payload) -> ev.Event:
        return await self.store.append(self.run, payload)

    async def keep(self, body: bytes) -> str:
        return await self.store.keep(self.run, body)

    async def fetch(self, digest: str) -> bytes:
        body = await self.store.fetch(self.run, digest)
        if body is None:
            raise KeyError(digest)
        return body
