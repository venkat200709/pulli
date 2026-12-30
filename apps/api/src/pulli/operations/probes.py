import asyncio
import logging
import shutil
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

import httpx
from sqlalchemy import case, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert

from pulli import measures
from pulli.live.rows import SourceRow
from pulli.models.base import Model, ModelUnavailable
from pulli.operations.rows import BackupRow, ProbeRow
from pulli.sandbox import SandboxUnavailable, Toolbox
from pulli.shapes import Frozen
from pulli.store import Store

log = logging.getLogger("pulli.probes")

Part = Literal["website", "worker", "model", "sandbox", "news", "backup"]
PARTS: tuple[Part, ...] = ("website", "worker", "model", "sandbox", "news", "backup")
WAIT_SECONDS = 20
STALE = timedelta(minutes=5)
SHOWN_DAYS = 90
BACKUP_AGE = timedelta(hours=30)
LONGEST_WAIT = timedelta(minutes=15)
QUEUES = text("""
    select queue_name as queue,
        count(*) filter (where status = 'todo' and coalesce(scheduled_at, now()) <= now()) as waiting,
        coalesce(extract(epoch from now() - min(coalesce(scheduled_at, asked.at))
            filter (where status = 'todo' and coalesce(scheduled_at, now()) <= now())), 0)::float as oldest,
        count(*) filter (where status = 'failed') as failed
    from procrastinate_jobs job
    left join lateral (
        select min(event.at) as at from procrastinate_events event where event.job_id = job.id
    ) asked on true
    group by queue_name
""")


class Day(Frozen):
    day: date
    held: float


class Standing(Frozen):
    part: Part
    works: bool | None
    at: datetime | None
    days: tuple[Day, ...]


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Probes:
    store: Store
    model: Model
    sandbox: Toolbox
    website: str
    news: bool
    prices: Mapping[str, float]

    async def _website(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                page = await client.get(f"{self.website}/sign-in", follow_redirects=False)
                live = await client.get(f"{self.website}/api/live")
        except httpx.HTTPError:
            return False
        return page.status_code < 400 and live.status_code == 200

    async def _model(self) -> bool:
        try:
            await self.model.info()
        except ModelUnavailable:
            return False
        return True

    async def _sandbox(self) -> bool:
        try:
            await self.sandbox.tools()
        except SandboxUnavailable:
            return False
        return True

    async def _news(self) -> bool:
        ours = SourceRow.name.not_like("gate:%")
        async with self.store.session() as session:
            asked, down = (await session.execute(select(func.count(), func.count(SourceRow.trouble)).where(ours))).one()
        return not self.news or down * 2 <= asked

    async def _queues(self) -> bool:
        async with self.store.session() as session:
            rows = (await session.execute(QUEUES)).all()
        for queue, waiting, oldest, failed in rows:
            measures.waiting.set(waiting, {"queue": queue})
            measures.oldest.set(oldest, {"queue": queue})
            measures.failed.set(failed, {"queue": queue})
        return all(oldest < LONGEST_WAIT.total_seconds() for _, _, oldest, _ in rows)

    async def _backup(self) -> bool:
        async with self.store.session() as session:
            newest = await session.scalar(select(func.max(BackupRow.at)))
        if newest is None:
            return False
        age = now() - newest
        measures.backup_age.set(age.total_seconds())
        return age < BACKUP_AGE

    async def _held(self, part: Part, ask: Callable[[], Awaitable[bool]]) -> bool:
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                return await ask()
        except Exception as error:
            log.warning("a probe broke", extra={"fields": {"part": part, "error": type(error).__name__}})
            return False

    async def round(self) -> dict[Part, bool]:
        asks: Mapping[Part, Callable[[], Awaitable[bool]]] = {
            "website": self._website,
            "worker": self._queues,
            "model": self._model,
            "sandbox": self._sandbox,
            "news": self._news,
            "backup": self._backup,
        }
        held = await asyncio.gather(*(self._held(part, ask) for part, ask in asks.items()))
        found = dict(zip(asks, held, strict=True))
        for part, works in found.items():
            measures.part_works.set(int(works), {"part": part})
        for kind, dollars in self.prices.items():
            measures.price.set(dollars, {"kind": kind})
        disk = shutil.disk_usage("/")
        measures.disk_free.set(disk.free / disk.total)
        await self._keep(found)
        return found

    async def _keep(self, found: Mapping[Part, bool]) -> None:
        today = now().date()
        async with self.store.session.begin() as session:
            for part, works in found.items():
                fresh = insert(ProbeRow).values(part=part, day=today, asked=1, held=int(works), works=works)
                changed = {
                    "asked": ProbeRow.asked + 1,
                    "held": ProbeRow.held + case((fresh.excluded.works, 1), else_=0),
                    "works": fresh.excluded.works,
                    "at": func.now(),
                }
                await session.execute(fresh.on_conflict_do_update(index_elements=["part", "day"], set_=changed))
            await session.execute(delete(ProbeRow).where(ProbeRow.day < today - timedelta(days=SHOWN_DAYS)))


async def standing(store: Store) -> list[Standing]:
    async with store.session() as session:
        rows = list(await session.scalars(select(ProbeRow).order_by(ProbeRow.day)))
    found: list[Standing] = []
    for part in PARTS:
        mine = [row for row in rows if row.part == part]
        last = mine[-1] if mine else None
        fresh = last is not None and now() - last.at < STALE
        works = last.works if last and fresh else (False if part == "worker" and last else None)
        days = tuple(Day(day=row.day, held=row.held / row.asked) for row in mine)
        found.append(Standing(part=part, works=works, at=last.at if last else None, days=days))
    return found
