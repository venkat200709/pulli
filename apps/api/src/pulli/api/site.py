from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request
from procrastinate import App
from pydantic import BaseModel

from pulli import assembly
from pulli.api.guard import Limit
from pulli.api.hub import Hub
from pulli.benchmark.results import Results
from pulli.library import Library
from pulli.models.base import Model
from pulli.queue import queue
from pulli.settings import Settings
from pulli.state import RunState, fold
from pulli.store import Store

RunId = Annotated[str, Path(pattern=r"^[a-z2-9]{4}-[a-z2-9]{4}$")]


class Refusal(BaseModel):
    message: str
    next_step: str


class Services:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = Store(settings.database_url)
        self.jobs: App = queue(settings.psycopg_url)
        self.hub = Hub(settings.psycopg_url)
        self.library = Library(settings.controls_dir)
        self.results = Results(settings.results_dir)
        self.model: Model = assembly.model(settings)
        self.limit = Limit(settings.runs_per_minute)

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


def conflict(message: str, next_step: str) -> HTTPException:
    return HTTPException(409, {"message": message, "next_step": next_step})


async def state_of(given: Services, run: str) -> RunState:
    events = await given.store.events(run)
    if not events:
        raise missing()
    return fold(run, (event.payload for event in events))
