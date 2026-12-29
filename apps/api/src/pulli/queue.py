from procrastinate import App, PsycopgConnector
from procrastinate.exceptions import AlreadyEnqueued

TASK = "pulli.run"
QUEUE = "runs"


def queue(url: str) -> App:
    return App(connector=PsycopgConnector(conninfo=url, min_size=1, max_size=6))


async def enqueue(app: App, run: str) -> bool:
    try:
        await app.configure_task(TASK, queue=QUEUE, lock=run, queueing_lock=run).defer_async(run=run)
    except AlreadyEnqueued:
        return False
    return True
