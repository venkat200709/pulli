import hashlib
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar, Literal

from sqlalchemy import (
    DateTime,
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

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
STATUS: dict[str, str] = {
    "run.created": "running",
    "intent.asked": "waiting",
    "intent.answered": "running",
    "intent.outside": "stopped",
    "run.failed": "failed",
    "run.finished": "finished",
}


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSONB(),
        str: Text(),
        datetime: DateTime(timezone=True),
    }


class RunRow(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(primary_key=True)
    request: Mapped[str]
    benchmark: Mapped[str]
    parent: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="running")
    outcome: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (Index("runs_newest_first", created_at.desc()),)


class EventRow(Base):
    __tablename__ = "events"
    __table_args__ = (ForeignKeyConstraint(["run"], ["runs.id"], ondelete="CASCADE"),)

    run: Mapped[str] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]
    payload: Mapped[dict[str, Any]]
    at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class BlobRow(Base):
    __tablename__ = "blobs"
    __table_args__ = (ForeignKeyConstraint(["run"], ["runs.id"], ondelete="CASCADE"),)

    run: Mapped[str] = mapped_column(primary_key=True)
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
    select run, seq, type, (payload->>'round')::int as round, payload->>'accepted' = 'true' as accepted,
        coalesce(jsonb_array_length(payload->'dots'), 0) as dots,
        jsonb_path_query_array(payload, '$.judged.dots[*].state') as states,
        jsonb_path_query_array(payload, '$.newcomer_results[*].state') as joining,
        coalesce(jsonb_array_length(payload #> '{judged,losses}'), 0) as missing
    from events
    where run = any(:runs) and type in ('controls.found', 'code.checked', 'round.settled', 'dots.joined')
    order by run, seq
""")


@dataclass
class Standing:
    states: list[str]
    missing: int = 0
    round: int = 0


class OutOfDate(Exception):
    pass


def new_id() -> str:
    letters = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{letters[:4]}-{letters[4:]}"


def _event(row: EventRow) -> ev.Event:
    return ev.Event(run=row.run, seq=row.seq, at=row.at, payload=ev.payloads.validate_python(row.payload))


class Store:
    def __init__(self, url: str) -> None:
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)

    async def close(self) -> None:
        await self.engine.dispose()

    async def create(self, created: ev.RunCreated) -> str:
        run = new_id()
        async with self.session.begin() as session:
            session.add(RunRow(id=run, request=created.request, benchmark=created.benchmark, parent=created.parent))
            await session.flush()
            await self._append(session, run, created)
        return run

    async def run(self, run: str) -> RunRow | None:
        async with self.session() as session:
            return await session.get(RunRow, run)

    async def events(self, run: str, after: int = 0) -> list[ev.Event]:
        async with self.session() as session:
            rows = await session.scalars(
                select(EventRow).where(EventRow.run == run, EventRow.seq > after).order_by(EventRow.seq)
            )
            return [_event(row) for row in rows]

    async def _append(self, session: AsyncSession, run: str, payload: ev.Payload, after: int | None = None) -> ev.Event:
        await session.execute(select(RunRow.id).where(RunRow.id == run).with_for_update())
        last = await session.scalar(select(func.max(EventRow.seq)).where(EventRow.run == run))
        if after is not None and last != after:
            raise OutOfDate(run)
        row = EventRow(run=run, seq=(last or 0) + 1, type=payload.type, payload=payload.model_dump(mode="json"))
        session.add(row)
        await session.flush()
        if status := STATUS.get(payload.type):
            changed = await session.get_one(RunRow, run)
            changed.status = status
            if isinstance(payload, ev.RunFinished):
                changed.outcome = payload.outcome
        await session.refresh(row, ["at"])
        return _event(row)

    async def append(self, run: str, payload: ev.Payload, after: int | None = None) -> ev.Event:
        async with self.session.begin() as session:
            return await self._append(session, run, payload, after)

    async def keep(self, run: str, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()
        async with self.session.begin() as session:
            await session.execute(insert(BlobRow).values(run=run, digest=digest, body=body).on_conflict_do_nothing())
        return digest

    async def fetch(self, run: str, digest: str) -> bytes | None:
        async with self.session() as session:
            row = await session.get(BlobRow, (run, digest))
            return row.body if row else None

    async def runs(self, words: Sequence[str], found: Found | None, before: str | None, limit: int) -> list[RunRow]:
        query = select(RunRow).order_by(RunRow.created_at.desc(), RunRow.id.desc()).limit(limit)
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

    async def share(self, run: str) -> str:
        async with self.session.begin() as session:
            await session.execute(
                insert(ShareRow)
                .values(token=secrets.token_urlsafe(24), run=run)
                .on_conflict_do_nothing(index_elements=["run"], index_where=text("ended_at is null"))
            )
            return await session.scalar(self._open_share(run)) or ""

    def _open_share(self, run: str) -> Select[str]:
        return select(ShareRow.token).where(ShareRow.run == run, ShareRow.ended_at.is_(None))

    async def shared_as(self, run: str) -> str | None:
        async with self.session() as session:
            return await session.scalar(self._open_share(run))

    async def unshare(self, run: str) -> None:
        async with self.session.begin() as session:
            await session.execute(
                update(ShareRow).where(ShareRow.run == run, ShareRow.ended_at.is_(None)).values(ended_at=func.now())
            )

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
