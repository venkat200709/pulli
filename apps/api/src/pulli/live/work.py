import logging
from dataclasses import dataclass

from procrastinate import App, JobContext, RetryStrategy
from sqlalchemy import text

from pulli.accounts.keeping import Keeping
from pulli.accounts.work import cleared
from pulli.live.events import StackNotified
from pulli.live.exceptions import Exceptions
from pulli.live.news import News
from pulli.live.notices import notice, opened, ran_out
from pulli.live.outward import NotAllowed, NotDelivered, host_of, send
from pulli.live.recheck import Recheck
from pulli.live.stacks import Stacks, with_checks
from pulli.live.tending import Tending
from pulli.live.watches import Watches
from pulli.live.watchroom import Watchroom
from pulli.models.base import Model
from pulli.queue import NEWS, NOTICES, STACKS, TASKS, UPKEEP, WATCHES, enqueue
from pulli.sandbox import SandboxUnavailable, Toolbox

log = logging.getLogger("pulli.live")

EVERY_MINUTE = "* * * * *"
EVERY_NIGHT = "20 3 * * *"
NOTICE_TRIES = 5
LEFT_ALONE = {
    WATCHES: text("""
        select id from watches
        where ended_at is null and started_at < now() - interval '30 seconds' and not exists (
            select 1 from procrastinate_jobs job where job.lock = watches.id and job.status in ('todo', 'doing')
        )
    """),
    STACKS: text("""
        select id from stacks
        where removed_at is null and not exists (
            select 1 from procrastinate_jobs job where job.lock = stacks.id and job.status in ('todo', 'doing')
        ) and (select type from events where log = stacks.id order by seq desc limit 1) = 'stack.checking'
    """),
}


@dataclass(frozen=True)
class Live:
    stacks: Stacks
    watches: Watches
    sandbox: Toolbox
    room: Watchroom
    model: Model
    news: News | None
    exceptions: Exceptions
    keeping: Keeping
    inside: bool
    site: str
    look_seconds: float


def register(app: App, live: Live) -> None:
    recheck = Recheck(live.stacks, live.sandbox)
    tending = Tending(live.stacks, live.watches, live.room, live.look_seconds)

    @app.task(name=TASKS[STACKS], queue=STACKS, retry=2)
    async def check(name: str) -> None:
        row = await live.stacks.get(name)
        said = await recheck.run(name)
        if row and said and opened(said, row.standing["valid"]):
            await announce(name, notice(row, said, live.site))
        await cleared(live.stacks.store, TASKS[STACKS], name)

    async def announce(stack: str, body: dict[str, object]) -> None:
        if await live.stacks.webhook(stack):
            await tell.defer_async(stack=stack, body=body)

    @app.task(
        name="pulli.notice",
        queue=NOTICES,
        pass_context=True,
        retry=RetryStrategy(max_attempts=NOTICE_TRIES, exponential_wait=5),
    )
    async def tell(context: JobContext, stack: str, body: dict[str, object]) -> None:
        url = await live.stacks.webhook(stack)
        if url is None:
            return
        host = host_of(url)
        try:
            await send(url, body, live.inside)
        except (NotAllowed, NotDelivered):
            if context.job.attempts >= NOTICE_TRIES:
                await live.stacks.add(stack, StackNotified(host=host, sent=False))
            raise
        await live.stacks.add(stack, StackNotified(host=host, sent=True))

    @app.task(name=TASKS[WATCHES], queue=WATCHES, retry=2)
    async def watch(name: str) -> None:
        await tending.run(name)

    @app.periodic(cron=EVERY_MINUTE)
    @app.task(name="pulli.news", queue=NEWS, queueing_lock="news")
    async def news(timestamp: int) -> None:
        if live.news:
            await live.news.round(live.stacks, live.model)
        await cleared(live.stacks.store, "pulli.news")

    @app.periodic(cron=EVERY_MINUTE)
    @app.task(name="pulli.catch_up", queue=UPKEEP, queueing_lock="catch_up")
    async def catch_up(timestamp: int) -> None:
        for stack, title, resource in await live.exceptions.run_out():
            if row := await live.stacks.get(stack):
                await announce(stack, ran_out(row, title, resource, live.site))
        try:
            now = with_checks(await live.sandbox.tools(), live.stacks.library)
            await live.room.sweep([row.id for row in await live.watches.running()])
        except SandboxUnavailable as error:
            log.warning("the sandbox did not answer", extra={"fields": {"error": str(error)}})
            return
        for stack in await live.stacks.outdated(now):
            await enqueue(app, stack, STACKS)
        for queue, query in LEFT_ALONE.items():
            async with live.stacks.store.session() as session:
                alone = list(await session.scalars(query))
            for name in alone:
                await enqueue(app, name, queue)
        await cleared(live.stacks.store, "pulli.catch_up")

    @app.periodic(cron=EVERY_NIGHT)
    @app.task(name="pulli.tidy", queue=UPKEEP, queueing_lock="tidy", retry=2)
    async def tidy(timestamp: int) -> None:
        expired = await live.keeping.tidy()
        log.info("tidied", extra={"fields": {"runs": expired}})
        await cleared(live.stacks.store, "pulli.tidy")
