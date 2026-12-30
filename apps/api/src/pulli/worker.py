import asyncio
import logging
import signal
import time
from dataclasses import replace

from procrastinate import App, JobContext, RetryStrategy
from sqlalchemy import select, text

from pulli import events as ev
from pulli import measures
from pulli.accounts.work import cleared
from pulli.assembly import tools
from pulli.budget import Budget, Metered
from pulli.live.assembly import at_work
from pulli.live.work import register as register_live
from pulli.operations.work import probes
from pulli.operations.work import register as register_probes
from pulli.pipeline import Pipeline, Tools
from pulli.queue import NEWS, NOTICES, RUNS, STACKS, TASKS, UPKEEP, WATCHES, enqueue, queue
from pulli.settings import Settings
from pulli.state import RunState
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


def _outcome(state: RunState) -> str:
    if state.outside:
        return "outside"
    return state.outcome or ("waiting" if state.question else "stopped")


def register(app: App, store: Store, given: Tools) -> None:
    @app.task(
        name=TASKS[RUNS], queue=RUNS, pass_context=True, retry=RetryStrategy(max_attempts=ATTEMPTS, exponential_wait=3)
    )
    async def work(context: JobContext, name: str) -> None:
        run = name
        with within_run(run), span("work", **{"pulli.run": run, "pulli.attempt": context.job.attempts}):
            started = time.monotonic()
            log.info("started")
            try:
                state = await Pipeline(given, PostgresJournal(store, run)).run()
            except Exception:
                log.exception("stopped")
                if context.job.attempts >= ATTEMPTS:
                    measures.runs.add(1, {"outcome": "gave up"})
                    await store.append(run, GAVE_UP)
                raise
            await cleared(store, TASKS[RUNS], run)
            seconds = round(time.monotonic() - started, 1)
            measures.runs.add(1, {"outcome": _outcome(state)})
            log.info("ended", extra={"fields": {"outcome": state.outcome, "seconds": seconds}})

    @app.periodic(cron="* * * * *")
    @app.task(name="pulli.recover", queue=UPKEEP, queueing_lock="recover", pass_context=True)
    async def recover(context: JobContext, timestamp: int) -> None:
        for job in await app.job_manager.get_stalled_jobs(seconds_since_heartbeat=STALLED_SECONDS):
            log.warning("retrying a job whose worker went away", extra={"fields": {"job": job.id}})
            await app.job_manager.retry_job(job)
        async with store.session() as session:
            lost = (await session.scalars(select(RunRow.id).where(RunRow.status == "running", WITHOUT_A_JOB))).all()
        for run in lost:
            await enqueue(app, run)
        await cleared(store, "pulli.recover")


def places(settings: Settings) -> dict[tuple[str, ...], int]:
    return {
        (RUNS,): settings.worker_runs,
        (STACKS,): 1,
        (WATCHES,): settings.watches + 1,
        (NEWS,): 1,
        (UPKEEP, NOTICES): 2,
    }


async def serve(app: App, settings: Settings) -> None:
    workers = [
        asyncio.create_task(
            app.run_worker_async(
                queues=list(queues),
                concurrency=most,
                shutdown_graceful_timeout=5,
                delete_jobs="successful",
                install_signal_handlers=False,
            )
        )
        for queues, most in places(settings).items()
    ]
    loop = asyncio.get_running_loop()
    for name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(name, lambda: [worker.cancel() for worker in workers])
    done, others = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
    for worker in others:
        worker.cancel()
    await asyncio.gather(*others, return_exceptions=True)
    for worker in done:
        if not worker.cancelled() and (error := worker.exception()):
            raise error


async def main() -> None:
    settings = Settings()
    start("pulli-worker")
    store, app = Store(settings.database_url), queue(settings.psycopg_url)
    given, budget = tools(settings), Budget(store, settings)
    if budget.most:
        given = replace(given, model=Metered(given.model, budget))
    register(app, store, given)
    register_live(app, at_work(settings, store, given))
    register_probes(app, probes(settings, store, given))
    async with app.open_async():
        log.info("ready")
        await serve(app, settings)
    await store.close()


if __name__ == "__main__":
    asyncio.run(main())
