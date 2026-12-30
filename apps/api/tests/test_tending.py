import asyncio
from collections.abc import AsyncIterator, Coroutine
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import update

from pulli.library import Library
from pulli.live.events import (
    BucketOpened,
    PartReady,
    PutBack,
    WatchAsked,
    WatchChanged,
    WatchDeployed,
    WatchDeploying,
    WatchEnded,
    WatchStarted,
    WishRefused,
)
from pulli.live.rows import WatchRow
from pulli.live.tending import Tending
from pulli.live.watches import Busy, Watches, pending
from pulli.migrate import migrate
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from pulli.store import Store
from tests.fakes import ACCESS
from tests.rooms import FakeRoom
from tests.test_stacks import Desk
from tests.test_store import URL

pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]
PUBLIC = "s3-no-public-principal@aws_s3_bucket.logs"


class Post(Desk):
    def __init__(self, store: Store, library: Library, index: Index, kolam: Kolam) -> None:
        super().__init__(store, library, index, kolam)
        self.watches, self.room = Watches(store), FakeRoom()
        self.tending = Tending(self.stacks, self.watches, self.room, 0.05)

    async def begin(self) -> str:
        return await self.watches.start(await self.stacks.save(await self.finished()), 1)

    async def ask(self, watch: str, wish: str, resource: str | None = None) -> None:
        await self.watches.add(watch, WatchAsked.model_validate({"wish": wish, "resource": resource}))

    async def last(self, watch: str, kind: type) -> list:
        return [event.payload for event in await self.watches.log(watch) if isinstance(event.payload, kind)]

    async def until(self, watch: str, kind: type, many: int = 1) -> object:
        async with asyncio.timeout(10):
            while len(found := await self.last(watch, kind)) < many:
                await asyncio.sleep(0.02)
        return found[-1]

    async def aged(self, watch: str, by: timedelta) -> None:
        async with self.store.session.begin() as session:
            past = datetime.now(UTC) - by
            await session.execute(update(WatchRow).where(WatchRow.id == watch).values(seen_at=past))

    async def _visit(self, watch: str) -> None:
        while True:
            await self.watches.seen(watch)
            await asyncio.sleep(2)

    @asynccontextmanager
    async def _beside(self, work: Coroutine[Any, Any, None]) -> AsyncIterator[asyncio.Task[None]]:
        task = asyncio.create_task(work)
        try:
            yield task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def tended(self, watch: str) -> AbstractAsyncContextManager[asyncio.Task[None]]:
        return self._beside(self.tending.run(watch))

    def visited(self, watch: str) -> AbstractAsyncContextManager[asyncio.Task[None]]:
        return self._beside(self._visit(watch))


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    migrate(URL)


@pytest.fixture
async def post(library: Library, index: Index, kolam: Kolam, monkeypatch) -> AsyncIterator[Post]:
    monkeypatch.setattr("pulli.live.tending.POLL_SECONDS", 0.02)
    store = Store(URL)
    found = Post(store, library, index, kolam)
    for row in await found.watches.running():
        await found.watches.end(row.id, "Another test is over")
    yield found
    await store.close()


async def test_a_change_opens_the_line_and_putting_it_back_closes_it(post: Post) -> None:
    watch = await post.begin()
    async with post.tended(watch) as task:
        deployed = await post.until(watch, WatchDeployed)
        assert deployed.judged.closed and not deployed.unproven and not deployed.left_out
        await post.ask(watch, "make_public", "aws_s3_bucket.logs")
        changed = await post.until(watch, WatchChanged)
        assert changed.opened == (PUBLIC,)
        assert changed.changes[0].settings[0].after == '{"Principal": "*"}'
        await post.ask(watch, "put_back")
        assert (await post.until(watch, PutBack)).judged.closed
        await post.ask(watch, "stop")
        assert (await post.until(watch, WatchEnded)).because == "It was stopped"
        await task
    kinds = [type(event.payload) for event in await post.watches.log(watch)]
    assert kinds[:5] == [WatchStarted, WatchDeploying, PartReady, WatchDeployed, WatchAsked]
    assert BucketOpened in kinds
    assert not post.room.open


async def test_a_change_that_goes_away_by_itself_closes_the_line(post: Post) -> None:
    watch = await post.begin()
    async with post.tended(watch):
        await post.until(watch, WatchDeployed)
        await post.ask(watch, "make_public", "aws_s3_bucket.logs")
        await post.until(watch, WatchChanged)
        post.room._public, post.room._news = False, True
        back = await post.until(watch, WatchChanged, 2)
    assert (back.changes, back.opened, back.judged.closed) == ((), (), True)


async def test_what_the_emulator_cannot_show_is_unproven_and_never_open(post: Post) -> None:
    post.room.weaker, post.room.without = True, ACCESS
    post.room.errors = [{"resource": "aws_s3_bucket_public_access_block.logs", "why": "Not supported"}]
    watch = await post.begin()
    async with post.tended(watch):
        deployed = await post.until(watch, WatchDeployed)
        assert deployed.left_out[0].why == "Not supported"
        assert set(deployed.unproven) == {
            "s3-encrypt-with-managed-key@aws_s3_bucket.logs",
            "s3-block-public-access@aws_s3_bucket.logs",
        }
        assert deployed.judged.closed
        await post.ask(watch, "make_public", "aws_s3_bucket.logs")
        changed = await post.until(watch, WatchChanged)
    assert changed.opened == (PUBLIC,)
    assert [loss.job for loss in changed.judged.losses] == ["stays_private"]


async def test_nobody_watching_means_no_looks_and_then_the_end(post: Post) -> None:
    watch = await post.begin()
    async with post.tended(watch) as task:
        await post.until(watch, WatchDeployed)
        await post.aged(watch, timedelta(minutes=2))
        await asyncio.sleep(0.2)
        looks = post.room.looks
        await asyncio.sleep(0.3)
        assert post.room.looks == looks
        await post.aged(watch, timedelta(minutes=6))
        assert "Nobody" in (await post.until(watch, WatchEnded)).because
        await task
    assert not post.room.open


async def test_a_new_worker_takes_over_where_the_last_one_stopped(post: Post) -> None:
    watch = await post.begin()
    async with post.tended(watch):
        await post.until(watch, WatchDeployed)
    await post.ask(watch, "make_public", "aws_s3_bucket.logs")
    async with post.tended(watch):
        await post.until(watch, WatchChanged)
    assert post.room.told.count("deploy") == 1
    post.room.open.clear()
    async with post.tended(watch):
        await post.until(watch, WatchDeployed, 2)
    assert post.room.told.count("deploy") == 2


@pytest.mark.parametrize("command", ["deploy", "look"])
async def test_an_emulator_that_fails_ends_the_watch_and_says_why(post: Post, command: str) -> None:
    post.room.breaks = command
    watch = await post.begin()
    async with post.tended(watch):
        ended = await post.until(watch, WatchEnded)
    assert ended.failed and ended.because == "The emulator said no"
    assert not post.room.open


async def test_a_wish_that_fails_is_answered_and_the_watch_goes_on(post: Post) -> None:
    post.room.breaks = "make_public"
    watch = await post.begin()
    async with post.tended(watch):
        await post.ask(watch, "make_public", "aws_s3_bucket.logs")
        assert (await post.until(watch, WishRefused)).message == "The emulator said no"
        assert not pending(await post.watches.log(watch))
        looks = post.room.looks
        await asyncio.sleep(0.3)
        assert post.room.looks > looks


async def test_one_watch_at_a_time_unless_the_other_is_unseen(post: Post) -> None:
    first = await post.begin()
    stack = await post.stacks.save(await post.finished())
    with pytest.raises(Busy):
        await post.watches.start(stack, 1)
    await post.aged(first, timedelta(minutes=1))
    second = await post.watches.start(stack, 1)
    assert await post.watches.start(stack, 1) == second != first
    assert [item.wish for item in pending(await post.watches.log(first))] == ["stop"]


async def test_a_watch_of_a_removed_stack_ends(post: Post) -> None:
    watch = await post.begin()
    row = await post.watches.get(watch)
    assert row
    await post.stacks.remove(row.stack)
    await post.tending.run(watch)
    assert (await post.until(watch, WatchEnded)).because == "The stack was removed"
