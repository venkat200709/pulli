import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request
from procrastinate import App
from pydantic import BaseModel

from pulli import events as ev
from pulli.accounts.github import GitHub
from pulli.accounts.keeping import Keeping
from pulli.accounts.people import Accounts
from pulli.accounts.roles import Seat
from pulli.api.guard import LOOPBACK, Limit
from pulli.api.hub import Hub
from pulli.assembly import model
from pulli.benchmark.results import Results
from pulli.intake import Given
from pulli.library import Library
from pulli.live.assembly import news
from pulli.live.exceptions import Exceptions
from pulli.live.gates import Gates
from pulli.live.stacks import Stacks
from pulli.live.watches import Watches
from pulli.models.base import Model
from pulli.names import RUN_ID
from pulli.queue import enqueue, queue
from pulli.settings import Settings
from pulli.state import RunState, fold
from pulli.store import Store
from pulli.telemetry import open_trace, within_run

log = logging.getLogger("pulli.api")

RunId = Annotated[str, Path(pattern=RUN_ID)]


class Refusal(BaseModel):
    message: str
    next_step: str


class Created(BaseModel):
    id: str


class Unsafe(Exception):
    pass


class Services:
    def __init__(self, settings: Settings) -> None:
        if not settings.signs_in and settings.public_host not in LOOPBACK:
            raise Unsafe(
                f"Without sign-in Pulli answers only at localhost, and PULLI_PUBLIC_URL is {settings.public_url}"
            )
        self.settings = settings
        self.store = Store(settings.database_url)
        self.accounts = Accounts(self.store)
        self.github = GitHub(
            settings.github_url,
            settings.github_api,
            settings.github_client,
            settings.github_secret.get_secret_value(),
        )
        self.jobs: App = queue(settings.psycopg_url)
        self.hub = Hub(settings.psycopg_url)
        self.library = Library(settings.controls_dir)
        self.results = Results(settings.results_dir)
        self.stacks = Stacks(self.store, self.library)
        self.watches = Watches(self.store)
        self.news = news(settings, self.store, self.library)
        self.gates = Gates(self.store, settings.github_token.get_secret_value(), settings.hearing)
        self.exceptions = Exceptions(self.store)
        self.keeping = Keeping(self.store)
        self.model: Model = model(settings)
        self.drawing = asyncio.Semaphore(1)
        self.limit = Limit(settings.runs_per_minute)
        self.requests = Limit(settings.requests_per_minute)
        self.doors = Limit(20)
        self.lookups = Limit(20)

    @asynccontextmanager
    async def open(self) -> AsyncGenerator[None]:
        async with self.jobs.open_async(), self.hub.running():
            yield
        await self.store.close()


def services(request: Request) -> Services:
    return request.app.state.services


Site = Annotated[Services, Depends(services)]


def missing() -> HTTPException:
    return HTTPException(404, {"message": "There is no run with this ID", "next_step": "Check the link."})


def needs_accounts(given: Services) -> None:
    if not given.settings.signs_in:
        raise conflict("This Pulli runs for one person", "Switch on sign-in with GitHub to work with others.")


def conflict(message: str, next_step: str) -> HTTPException:
    return HTTPException(409, {"message": message, "next_step": next_step})


async def state_of(given: Services, run: str) -> RunState:
    events = await given.store.events(run)
    if not events:
        raise missing()
    return fold(run, (event.payload for event in events))


async def begin(given: Services, seat: Seat, created: ev.RunCreated) -> Created:
    if not given.limit.allows(str(seat.person)):
        raise HTTPException(
            429, {"message": "Too many runs in one minute", "next_step": "Wait a minute, then try again."}
        )
    if created.benchmark not in given.library.benchmarks:
        raise HTTPException(
            422, {"message": "This benchmark version is not known", "next_step": "Pick one from the list."}
        )
    run = await given.store.create(created, seat.workspace, seat.person)
    with within_run(run):
        open_trace(run)
        await enqueue(given.jobs, run)
        log.info("created")
    return Created(id=run)


def to_repair(run: RunState, code: str) -> ev.RunCreated:
    first = run.given
    given = Given(
        code=code,
        repair=True,
        files=first.files if first else ("main.tf",),
        settings=first.settings if first else "",
    )
    return ev.RunCreated(request=run.request, benchmark=run.benchmark, parent=run.id, intent=run.intent, given=given)
