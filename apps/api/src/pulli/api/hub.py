import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

import psycopg

from pulli.events import Event
from pulli.store import Store

log = logging.getLogger("pulli.hub")

CHANNEL = "run_events"
FALLBACK_SECONDS = 15.0


class Hub:
    def __init__(self, url: str) -> None:
        self.url = url
        self._waiting: defaultdict[str, set[asyncio.Event]] = defaultdict(set)
        self._task: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None]:
        self._task = asyncio.create_task(self._listen())
        try:
            yield
        finally:
            self._task.cancel()

    async def _listen(self) -> None:
        delay = 0.5
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(self.url, autocommit=True) as connection:
                    await connection.execute(f"listen {CHANNEL}")
                    delay = 0.5
                    self._wake_all()
                    async for notice in connection.notifies():
                        for waiting in self._waiting.get(notice.payload, ()):
                            waiting.set()
            except psycopg.OperationalError:
                log.warning("lost the database connection, trying again")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 10)

    def _wake_all(self) -> None:
        for group in self._waiting.values():
            for waiting in group:
                waiting.set()

    async def follow(self, store: Store, run: str, after: int) -> AsyncIterator[Event | None]:
        fresh = asyncio.Event()
        self._waiting[run].add(fresh)
        try:
            while True:
                fresh.clear()
                for event in await store.events(run, after):
                    after = event.seq
                    yield event
                try:
                    await asyncio.wait_for(fresh.wait(), FALLBACK_SECONDS)
                except TimeoutError:
                    yield None
        finally:
            self._waiting[run].discard(fresh)
            if not self._waiting[run]:
                del self._waiting[run]
