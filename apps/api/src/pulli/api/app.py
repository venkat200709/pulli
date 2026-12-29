import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from procrastinate import App
from pydantic import BaseModel, Field, StringConstraints

from pulli import assembly
from pulli import events as ev
from pulli.api.guard import Limit, guard, refused
from pulli.api.hub import Hub
from pulli.intent import IntentSpec
from pulli.library import Benchmark, Check, Library, Unchecked
from pulli.models.base import Model, ModelUnavailable
from pulli.queue import enqueue, queue
from pulli.settings import Settings
from pulli.state import RunState, fold
from pulli.store import OutOfDate, Store
from pulli.telemetry import open_trace, start, within_run

log = logging.getLogger("pulli.api")

RunId = Annotated[str, Path(pattern=r"^[a-z2-9]{4}-[a-z2-9]{4}$")]
Request_ = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=1000)]
ENDED = {"run.finished", "intent.outside"}


class NewRun(BaseModel):
    request: Request_
    benchmark: str | None = None


class Revision(BaseModel):
    intent: IntentSpec


class Answer(BaseModel):
    question: str
    choice: str


class Created(BaseModel):
    id: str


class Refusal(BaseModel):
    message: str
    next_step: str


class LibraryControl(BaseModel):
    slug: str
    title: str
    summary: str
    when_open: str
    numbers: dict[str, str]
    applies_to: tuple[str, ...]
    checks: tuple[Check, ...]
    reviewed_by: str | None


class LibraryView(BaseModel):
    version: str
    default_benchmark: str
    benchmarks: dict[str, Benchmark]
    controls: list[LibraryControl]
    not_visible: tuple[Unchecked, ...]
    not_covered: tuple[Unchecked, ...]


class Health(BaseModel):
    database: bool
    model: bool
    model_name: str
    message: str | None = Field(description="What to do when something is not ready")


class Services:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = Store(settings.database_url)
        self.jobs: App = queue(settings.psycopg_url)
        self.hub = Hub(settings.psycopg_url)
        self.library = Library(settings.controls_dir)
        self.model: Model = assembly.model(settings)
        self.limit = Limit(settings.runs_per_minute)

    @asynccontextmanager
    async def open(self) -> AsyncGenerator[None]:
        async with self.jobs.open_async(), self.hub.running():
            yield
        await self.store.close()


def services(request: Request) -> Services:
    return request.app.state.services


Given = Annotated[Services, Depends(services)]


def missing() -> HTTPException:
    return HTTPException(404, {"message": "There is no run with this ID", "next_step": "Check the link."})


def conflict(message: str, next_step: str) -> HTTPException:
    return HTTPException(409, {"message": message, "next_step": next_step})


async def state_of(given: Services, run: str) -> RunState:
    events = await given.store.events(run)
    if not events:
        raise missing()
    return fold(run, (event.payload for event in events))


async def begin(given: Services, who: str, created: ev.RunCreated) -> Created:
    if not given.limit.allows(who):
        raise HTTPException(
            429, {"message": "Too many runs in one minute", "next_step": "Wait a minute, then try again."}
        )
    if created.benchmark not in given.library.benchmarks:
        raise HTTPException(
            422, {"message": "This benchmark version is not known", "next_step": "Pick one from the list."}
        )
    run = await given.store.create(created)
    with within_run(run):
        open_trace(run)
        await enqueue(given.jobs, run)
        log.info("created")
    return Created(id=run)


def _who(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_app(settings: Settings | None = None) -> FastAPI:
    given = Services(settings or Settings())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        start("pulli-api")
        async with given.open():
            log.info("ready")
            yield

    app = FastAPI(
        title="Pulli",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        responses={422: {"model": Refusal}},
    )
    app.state.services = given
    app.middleware("http")(guard)

    @app.middleware("http")
    async def access_log(request: Request, call_next: ...) -> Response:
        began = time.monotonic()
        response: Response = await call_next(request)
        fields = {
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "ms": round((time.monotonic() - began) * 1000),
        }
        if request.url.path != "/api/live":
            log.info("answered", extra={"fields": fields})
        return response

    @app.exception_handler(HTTPException)
    async def said_plainly(_: Request, error: HTTPException) -> JSONResponse:
        detail = error.detail if isinstance(error.detail, dict) else {"message": str(error.detail), "next_step": ""}
        return JSONResponse(detail, error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        if first["loc"][-1] == "request":
            return refused(422, "The request needs 8 to 1,000 characters", "Describe what you need and who uses it.")
        where = ".".join(str(part) for part in first["loc"][1:])
        return refused(422, f"{where}: {first['msg']}", "Correct it and send it again.")

    @app.get("/api/live")
    async def live() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/health")
    async def health(given: Given) -> Health:
        async def model_problem() -> str | None:
            try:
                async with asyncio.timeout(3):
                    await given.model.info()
            except ModelUnavailable as error:
                return str(error)
            except TimeoutError:
                return "The model is not answering"
            return None

        async def database() -> bool:
            try:
                async with asyncio.timeout(3):
                    return await given.store.ready()
            except Exception:
                return False

        problem, ready = await asyncio.gather(model_problem(), database())
        message = "The database is not answering" if not ready else problem
        return Health(database=ready, model=problem is None, model_name=given.settings.model, message=message)

    @app.get("/api/library")
    async def library(given: Given) -> LibraryView:
        found = given.library
        return LibraryView(
            version=found.version,
            default_benchmark=found.default_benchmark,
            benchmarks=found.benchmarks,
            controls=[LibraryControl.model_validate(item.model_dump()) for item in found.controls.values()],
            not_visible=found.not_visible,
            not_covered=found.not_covered,
        )

    @app.post("/api/runs", status_code=201)
    async def create_run(new: NewRun, request: Request, given: Given) -> Created:
        benchmark = new.benchmark or given.library.default_benchmark
        return await begin(given, _who(request), ev.RunCreated(request=new.request, benchmark=benchmark))

    @app.post("/api/runs/{run}/revise", status_code=201)
    async def revise_run(run: RunId, revision: Revision, request: Request, given: Given) -> Created:
        before = await state_of(given, run)
        if before.intent is None:
            raise conflict("This run has no assumptions to change yet", "Wait for the first stage to finish.")
        names = [item.address for item in revision.intent.resources]
        if names != [item.address for item in before.intent.resources]:
            raise conflict("The resources come from the request", "Change the request to add or remove one.")
        created = ev.RunCreated(request=before.request, benchmark=before.benchmark, parent=run, intent=revision.intent)
        return await begin(given, _who(request), created)

    @app.post("/api/runs/{run}/answer", status_code=202)
    async def answer_run(run: RunId, answer: Answer, given: Given) -> Created:
        events = await given.store.events(run)
        state = fold(run, (event.payload for event in events))
        seq = events[-1].seq if events else 0
        question = state.question
        if question is None or question.id != answer.question:
            raise conflict("This question is already answered", "Reload the page to see the run.")
        if answer.choice not in {choice.id for choice in question.choices}:
            raise HTTPException(
                422, {"message": "This is not one of the answers", "next_step": "Pick one from the list."}
            )
        with within_run(run):
            answered = ev.IntentAnswered(question=answer.question, choice=answer.choice)
            try:
                await given.store.append(run, answered, after=seq)
            except OutOfDate as error:
                raise conflict("This question is already answered", "Reload the page to see the run.") from error
            await enqueue(given.jobs, run)
        return Created(id=run)

    @app.post("/api/runs/{run}/continue", status_code=202)
    async def continue_run(run: RunId, given: Given) -> Created:
        state = await state_of(given, run)
        if state.failed is None:
            raise conflict("This run did not stop", "Reload the page to see it.")
        await enqueue(given.jobs, run)
        return Created(id=run)

    @app.get("/api/runs/{run}/log")
    async def run_log(run: RunId, given: Given) -> list[ev.Event]:
        events = await given.store.events(run)
        if not events:
            raise missing()
        return events

    @app.get("/api/runs/{run}/stream", response_class=StreamingResponse)
    async def run_stream(
        run: RunId,
        given: Given,
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[int | None, Header(ge=0)] = None,
    ) -> StreamingResponse:
        if await given.store.run(run) is None:
            raise missing()
        lines = _stream(given, run, last_event_id if last_event_id is not None else after)
        headers = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"}
        return StreamingResponse(lines, media_type="text/event-stream", headers=headers)

    @app.get("/api/runs/{run}/{kept}")
    async def download(run: RunId, kept: Literal["evidence.zip", "report.json"], given: Given) -> Response:
        proof = (await state_of(given, run)).proof
        if proof is None:
            raise conflict("The report is not ready yet", "Wait for the run to finish.")
        zipped = kept == "evidence.zip"
        body = await given.store.fetch(run, proof.bundle if zipped else proof.report)
        if body is None:
            raise missing()
        name = f"pulli-{run}.zip" if zipped else f"pulli-{run}-report.json"
        headers = {"Content-Disposition": f'attachment; filename="{name}"'}
        return Response(body, media_type="application/zip" if zipped else "application/json", headers=headers)

    return app


async def _stream(given: Services, run: str, after: int) -> AsyncIterator[str]:
    yield "retry: 1000\n\n"
    async for event in given.hub.follow(given.store, run, after):
        if event is None:
            yield ": still here\n\n"
            continue
        body = json.dumps(event.model_dump(mode="json"), separators=(",", ":"), ensure_ascii=False)
        yield f"id: {event.seq}\ndata: {body}\n\n"
        if event.payload.type in ENDED:
            yield "event: end\ndata: {}\n\n"
            return
