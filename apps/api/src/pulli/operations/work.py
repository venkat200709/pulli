from procrastinate import App

from pulli.accounts.work import cleared
from pulli.assembly import sandbox
from pulli.operations.probes import Probes
from pulli.pipeline import Tools
from pulli.queue import UPKEEP
from pulli.settings import Settings
from pulli.store import Store


def probes(settings: Settings, store: Store, given: Tools) -> Probes:
    return Probes(
        store=store,
        model=given.model,
        sandbox=sandbox(settings),
        website=(settings.web_url or settings.public_url).rstrip("/"),
        news=settings.news,
        prices={"prompt": settings.price_prompt, "answer": settings.price_answer},
    )


def register(app: App, probes: Probes) -> None:
    @app.periodic(cron="* * * * *")
    @app.task(name="pulli.probe", queue=UPKEEP, queueing_lock="probe")
    async def probe(timestamp: int) -> None:
        await probes.round()
        await cleared(probes.store, "pulli.probe")
