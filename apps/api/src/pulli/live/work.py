import logging
from dataclasses import dataclass

from procrastinate import App, JobContext, RetryStrategy
from sqlalchemy import text

from pulli.live.events import StackNotified
from pulli.live.news import News
from pulli.live.notices import host_of, notice, opened, send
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
    webhook: str
    site: str
    look_seconds: float


def register(app: App, live: Live) -> None:
    recheck = Recheck(live.stacks, live.sandbox)
    tending = Tending(live.stacks, live.watches, live.room, live.look_seconds)

    @app.task(name=TASKS[STACKS], queue=STACKS, retry=2)
    async def check(name: str) -> None:
        row = await live.stacks.get(name)
        said = await recheck.run(name)
        if row and said and live.webhook and opened(said, row.standing["valid"]):
            await tell.defer_async(stack=name, body=notice(row, said, live.site))

    @app.task(
        name="pulli.notice",
        queue=NOTICES,
        pass_context=True,
        retry=RetryStrategy(max_attempts=NOTICE_TRIES, exponential_wait=5),
    )
    async def tell(context: JobContext, stack: str, body: dict[str, object]) -> None:
        host = host_of(live.webhook)
        try:
            await send(live.webhook, body)
        except Exception:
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

    @app.periodic(cron=EVERY_MINUTE)
    @app.task(name="pulli.catch_up", queue=UPKEEP, queueing_lock="catch_up")
    async def catch_up(timestamp: int) -> None:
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
