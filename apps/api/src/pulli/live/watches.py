from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, text, update

from pulli.live.events import (
    WATCH_TYPES,
    BucketOpened,
    PutBack,
    WatchAsked,
    WatchEnded,
    WatchEvent,
    WatchPayload,
    WishRefused,
    watch_payloads,
)
from pulli.live.rows import WatchRow
from pulli.names import new_id
from pulli.shapes import Frozen
from pulli.store import Store

UNSEEN = timedelta(seconds=45)
ABANDONED = timedelta(minutes=5)
ONE_AT_A_TIME = text("select pg_advisory_xact_lock(hashtext('pulli.watches'))")
WAKE = text("select pg_notify('run_events', :watch)")


class Busy(Exception):
    pass


class Attention(Frozen):
    ended: bool
    seen: bool
    abandoned: bool


def _event(row: Any) -> WatchEvent:
    return WatchEvent(
        watch=row.log, seq=row.seq, at=row.at, payload=watch_payloads.validate_python(row.payload, extra="ignore")
    )


def pending(events: Sequence[WatchEvent]) -> list[WatchAsked]:
    wishes: list[WatchAsked] = []
    for event in events:
        if isinstance(event.payload, WatchAsked):
            wishes.append(event.payload)
        elif isinstance(event.payload, BucketOpened | PutBack | WishRefused):
            wishes = wishes[1:]
    return wishes


class Watches:
    def __init__(self, store: Store) -> None:
        self.store = store

    async def start(self, stack: str, most: int) -> str:
        running = select(WatchRow).where(WatchRow.ended_at.is_(None)).with_for_update()
        async with self.store.session.begin() as session:
            await session.execute(ONE_AT_A_TIME)
            rows = list(await session.scalars(running))
            if mine := next((row for row in rows if row.stack == stack), None):
                mine.seen_at = func.now()
                return mine.id
            now = await session.scalar(select(func.now()))
            assert now
            unseen = [row for row in rows if row.seen_at < now - UNSEEN]
            if len(rows) - len(unseen) >= most:
                raise Busy
            for row in unseen:
                await self.store.write(session, row.id, WatchAsked(wish="stop"))
            watch = new_id()
            await self.store.open_log(session, watch, "watch")
            session.add(WatchRow(id=watch, stack=stack))
            return watch

    async def get(self, watch: str) -> WatchRow | None:
        async with self.store.session() as session:
            return await session.get(WatchRow, watch)

    async def running(self) -> list[WatchRow]:
        async with self.store.session() as session:
            return list(await session.scalars(select(WatchRow).where(WatchRow.ended_at.is_(None))))

    async def log(self, watch: str, after: int = 0) -> list[WatchEvent]:
        return [_event(row) for row in await self.store.rows(watch, after) if row.type in WATCH_TYPES]

    async def add(self, watch: str, *payloads: WatchPayload) -> None:
        async with self.store.session.begin() as session:
            for payload in payloads:
                await self.store.write(session, watch, payload)

    async def seen(self, watch: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(update(WatchRow).where(WatchRow.id == watch).values(seen_at=func.now()))

    async def looked(self, watch: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(update(WatchRow).where(WatchRow.id == watch).values(looked_at=func.now()))
            await session.execute(WAKE, {"watch": watch})

    async def attention(self, watch: str) -> Attention:
        since = func.now() - WatchRow.seen_at
        query = select(WatchRow.ended_at.is_not(None), since < UNSEEN, since > ABANDONED).where(WatchRow.id == watch)
        async with self.store.session() as session:
            found = (await session.execute(query)).one_or_none()
        ended, seen, abandoned = found or (True, False, True)
        return Attention(ended=ended, seen=seen, abandoned=abandoned)

    async def end(self, watch: str, because: str, failed: bool = False) -> None:
        async with self.store.session.begin() as session:
            row = await session.get(WatchRow, watch, with_for_update=True)
            if row and row.ended_at is None:
                row.ended_at = func.now()
                await self.store.write(session, watch, WatchEnded(because=because, failed=failed))
