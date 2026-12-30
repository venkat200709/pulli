from procrastinate import App, PsycopgConnector
from procrastinate.exceptions import AlreadyEnqueued

RUNS = "runs"
STACKS = "stacks"
NOTICES = "notices"
WATCHES = "watches"
NEWS = "news"
UPKEEP = "upkeep"
TASKS = {RUNS: "pulli.run", STACKS: "pulli.stack", WATCHES: "pulli.watch"}


def queue(url: str) -> App:
    return App(connector=PsycopgConnector(conninfo=url, min_size=1, max_size=10))


async def enqueue(app: App, name: str, queue: str = RUNS) -> bool:
    try:
        await app.configure_task(TASKS[queue], queue=queue, lock=name, queueing_lock=name).defer_async(name=name)
    except AlreadyEnqueued:
        return False
    return True
