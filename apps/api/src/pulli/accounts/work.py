from datetime import UTC, datetime
from typing import Any, Literal

from procrastinate import App
from procrastinate.exceptions import ConnectorException
from sqlalchemy import text

from pulli.accounts.roles import HOME, Seat
from pulli.shapes import Frozen
from pulli.store import Store

FAILED = text("""
    select job.id, job.task_name as task, job.attempts, run.id as run, coalesce(stack.id, watched.id) as stack,
        coalesce(run.request, stack.name, watched.name) as name,
        (select max(at) from procrastinate_events event where event.job_id = job.id) as at
    from procrastinate_jobs job
    left join runs run on run.id = job.lock
    left join stacks stack on stack.id = coalesce(job.args->>'stack', job.lock)
    left join watches watch on watch.id = job.lock
    left join stacks watched on watched.id = watch.stack
    left join runs parent on parent.id = coalesce(stack.run, watched.run)
    where job.status = 'failed' and coalesce(run.workspace, parent.workspace, :home) = :workspace
        and (cast(:job as bigint) is null or job.id = :job)
    order by job.id desc limit 100
""")
WAITING = text("select count(*) from procrastinate_jobs where status = 'todo' and scheduled_at is null")
DROP = text("delete from procrastinate_jobs where id = :job and status = 'failed'")
CLEAR = text("""
    delete from procrastinate_jobs
    where status = 'failed' and task_name = :task and (cast(:lock as text) is null or lock = :lock)
""")
Kind = Literal["run", "check", "watch", "message", "upkeep"]
KINDS: dict[str, Kind] = {
    "pulli.run": "run",
    "pulli.stack": "check",
    "pulli.watch": "watch",
    "pulli.notice": "message",
}


class Failed(Frozen):
    id: int
    kind: Kind
    task: str
    name: str | None
    run: str | None
    stack: str | None
    attempts: int
    at: datetime | None


class Work(Frozen):
    failed: list[Failed]
    waiting: int


class NoSuchWork(Exception):
    pass


async def work(store: Store, workspace: str) -> Work:
    async with store.session() as session:
        rows = (await session.execute(FAILED, {"workspace": workspace, "home": HOME, "job": None})).mappings().all()
        waiting = await session.scalar(WAITING) or 0
    failed = [Failed.model_validate({**row, "kind": KINDS.get(row["task"], "upkeep")}) for row in rows]
    return Work(failed=failed, waiting=waiting)


async def _mine(session: Any, seat: Seat, job: int) -> None:
    given = {"workspace": seat.workspace, "home": HOME, "job": job}
    if await session.scalar(FAILED, given) is None:
        raise NoSuchWork


async def again(store: Store, app: App, seat: Seat, job: int) -> None:
    async with store.session() as session:
        await _mine(session, seat, job)
    try:
        await app.job_manager.retry_job_by_id_async(job, datetime.now(UTC))
    except ConnectorException:
        await drop(store, seat, job)


async def drop(store: Store, seat: Seat, job: int) -> None:
    async with store.session.begin() as session:
        await _mine(session, seat, job)
        await session.execute(DROP, {"job": job})


async def cleared(store: Store, task: str, lock: str | None = None) -> None:
    async with store.session.begin() as session:
        await session.execute(CLEAR, {"task": task, "lock": lock})
