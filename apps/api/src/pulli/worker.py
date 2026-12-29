import asyncio
import logging
import time

from procrastinate import App, JobContext, RetryStrategy
from sqlalchemy import select, text

from pulli import events as ev
from pulli.assembly import tools
from pulli.pipeline import Pipeline, Tools
from pulli.queue import QUEUE, TASK, enqueue, queue
from pulli.settings import Settings
from pulli.store import PostgresJournal, RunRow, Store
from pulli.telemetry import span, start, within_run

log = logging.getLogger("pulli.worker")

ATTEMPTS = 3
STALLED_SECONDS = 30
GAVE_UP = ev.RunFailed(
    message="Something went wrong inside Pulli",
    next_step="Continue the run. Finished stages are kept.",
)
WITHOUT_A_JOB = text("""
    not exists (
        select 1 from procrastinate_jobs job
        where job.lock = runs.id and job.status in ('todo', 'doing')
    ) and runs.created_at < now() - interval '30 seconds'
""")


def register(app: App, store: Store, given: Tools) -> None:
    @app.task(name=TASK, queue=QUEUE, pass_context=True, retry=RetryStrategy(max_attempts=ATTEMPTS, exponential_wait=3))
    async def work(context: JobContext, run: str) -> None:
        with within_run(run), span("work", **{"pulli.run": run, "pulli.attempt": context.job.attempts}):
            started = time.monotonic()
            log.info("started")
            try:
                state = await Pipeline(given, PostgresJournal(store, run)).run()
            except Exception:
                log.exception("stopped")
                if context.job.attempts >= ATTEMPTS:
                    await store.append(run, GAVE_UP)
                raise
            seconds = round(time.monotonic() - started, 1)
            log.info("ended", extra={"fields": {"outcome": state.outcome, "seconds": seconds}})

    @app.periodic(cron="* * * * *")
    @app.task(name="pulli.recover", queue="upkeep", queueing_lock="recover", pass_context=True)
    async def recover(context: JobContext, timestamp: int) -> None:
        for job in await app.job_manager.get_stalled_jobs(seconds_since_heartbeat=STALLED_SECONDS):
            log.warning("retrying a job whose worker went away", extra={"fields": {"job": job.id}})
            await app.job_manager.retry_job(job)
        async with store.session() as session:
            lost = (await session.scalars(select(RunRow.id).where(RunRow.status == "running", WITHOUT_A_JOB))).all()
        for run in lost:
            await enqueue(app, run)


async def main() -> None:
    settings = Settings()
    start("pulli-worker")
    store, app = Store(settings.database_url), queue(settings.psycopg_url)
    register(app, store, tools(settings))
    async with app.open_async():
        log.info("ready")
        await app.run_worker_async(
            queues=[QUEUE, "upkeep"],
            concurrency=settings.worker_runs + 1,
            shutdown_graceful_timeout=5,
            delete_jobs="successful",
        )
    await store.close()


if __name__ == "__main__":
    asyncio.run(main())
