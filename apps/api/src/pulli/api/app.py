import asyncio
import logging
import re
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints

from pulli import events as ev
from pulli import measures
from pulli.accounts.keeping import StillBusy
from pulli.api.access import OPEN, Owner, Returning, Trier, Visitor
from pulli.api.benchmarks import results
from pulli.api.entry import entry
from pulli.api.guard import guard, refused
from pulli.api.live import live as live_routes
from pulli.api.reading import here, listing, reading, recorded, shared, showing
from pulli.api.risks import risks
from pulli.api.site import Created, Refusal, RunId, Services, Site, begin, conflict, state_of, to_repair
from pulli.api.status import status
from pulli.api.workspace import workspace
from pulli.intake import ONLY_CHECKED, File, NotReadable, named, take_in
from pulli.intent import IntentSpec
from pulli.library import Benchmark, Check, Unchecked
from pulli.models.base import ModelUnavailable
from pulli.queue import enqueue
from pulli.recipe import VERSION
from pulli.settings import Settings
from pulli.state import fold
from pulli.store import OutOfDate
from pulli.telemetry import start, within_run

log = logging.getLogger("pulli.api")
SHARED = re.compile(r"^(/api/shared/)[^/]+")

Request_ = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=1000)]


class NewRun(BaseModel):
    request: Request_
    benchmark: str | None = None


class Submission(BaseModel):
    files: list[File]
    benchmark: str | None = None
    repair: bool = True


class Revision(BaseModel):
    intent: IntentSpec


class Answer(BaseModel):
    question: str
    choice: str


class LibraryControl(BaseModel):
    slug: str
    title: str
    summary: str
    when_open: str
    numbers: dict[str, str]
    applies_to: tuple[str, ...]
    checks: tuple[Check, ...]
    seen_in: dict[str, tuple[str, ...]]
    proposed_by: str
    reviewed_by: str | None


class LibraryView(BaseModel):
    version: str
    default_benchmark: str
    benchmarks: dict[str, Benchmark]
    controls: list[LibraryControl]
    not_visible: tuple[Unchecked, ...]
    not_covered: tuple[Unchecked, ...]
    example: str = Field(description="A small stack with open checks, to try a repair on")


class Health(BaseModel):
    database: bool
    model: bool
    model_name: str
    message: str | None = Field(description="What to do when something is not ready")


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
        version=VERSION,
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
        seconds = time.monotonic() - began
        fields = {
            "method": request.method,
            "path": SHARED.sub(r"\1hidden", request.url.path),
            "status": response.status_code,
            "ms": round(seconds * 1000),
        }
        route = getattr(request.scope.get("route"), "path", "unknown")
        measures.answers.record(seconds, {"route": route, "status": f"{response.status_code // 100}xx"})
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

    @app.get("/api/live", dependencies=OPEN)
    async def live() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/health", dependencies=OPEN)
    async def health(given: Site) -> Health:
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

    @app.get("/api/library", dependencies=OPEN)
    async def library(given: Site) -> LibraryView:
        found = given.library
        return LibraryView(
            version=found.version,
            default_benchmark=found.default_benchmark,
            benchmarks=found.benchmarks,
            controls=[LibraryControl.model_validate(item.model_dump()) for item in found.controls.values()],
            not_visible=found.not_visible,
            not_covered=found.not_covered,
            example=found.example,
        )

    @app.post("/api/runs", status_code=201)
    async def create_run(new: NewRun, visit: Visitor, given: Site) -> Created:
        benchmark = new.benchmark or given.library.default_benchmark
        return await begin(given, visit, ev.RunCreated(request=new.request, benchmark=benchmark))

    @app.post("/api/runs/check", status_code=201)
    async def check_code(sent: Submission, visit: Visitor, given: Site) -> Created:
        try:
            code = await asyncio.to_thread(take_in, sent.files, sent.repair)
        except NotReadable as error:
            raise HTTPException(422, {"message": error.message, "next_step": error.next_step}) from error
        benchmark = sent.benchmark or given.library.default_benchmark
        return await begin(given, visit, ev.RunCreated(request=named(code), benchmark=benchmark, given=code))

    @app.post("/api/runs/{run}/repair", status_code=201)
    async def repair_run(run: RunId, visit: Returning, given: Site) -> Created:
        before = await state_of(given.store, run)
        standing = before.standing if before.rounds else None
        if before.outcome in {None, "closed"} or standing is None or standing.code is None or standing.refused:
            raise conflict("There is nothing here that a repair can close", "Reload the page to see the run.")
        if before.given and not before.given.is_plain:
            raise conflict(ONLY_CHECKED, "Change the lines that Pulli names, and check it again.")
        created = to_repair(before, standing.code)
        return await begin(given, visit, created)

    @app.post("/api/runs/{run}/revise", status_code=201)
    async def revise_run(run: RunId, revision: Revision, visit: Returning, given: Site) -> Created:
        before = await state_of(given.store, run)
        if before.intent is None:
            raise conflict("This run has no assumptions to change yet", "Wait for the first stage to finish.")
        names = [item.address for item in revision.intent.resources]
        if names != [item.address for item in before.intent.resources]:
            raise conflict("The resources come from the request", "Change the request to add or remove one.")
        if before.intent.declared != revision.intent.declared:
            raise conflict("The resources come from the code", "Check changed code as a new run.")
        created = ev.RunCreated(
            request=before.request,
            benchmark=before.benchmark,
            parent=run,
            intent=revision.intent,
            given=before.given if before.intent.declared else None,
        )
        return await begin(given, visit, created)

    @app.post("/api/runs/{run}/answer", status_code=202)
    async def answer_run(run: RunId, answer: Answer, seat: Trier, given: Site) -> Created:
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
    async def continue_run(run: RunId, seat: Trier, given: Site) -> Created:
        state = await state_of(given.store, run)
        if state.failed is None:
            raise conflict("This run did not stop", "Reload the page to see it.")
        await enqueue(given.jobs, run)
        return Created(id=run)

    @app.delete("/api/runs/{run}")
    async def delete_run(run: RunId, seat: Owner, given: Site) -> dict[str, bool]:
        try:
            await given.keeping.delete_run(seat, run)
        except StillBusy as error:
            raise conflict("This run is still going", "Wait for it to end, and stop its watch.") from error
        return {"ok": True}

    app.include_router(entry)
    app.include_router(workspace)
    app.include_router(listing)
    app.include_router(results)
    app.include_router(live_routes)
    app.include_router(risks)
    app.include_router(status)
    app.include_router(reading(here, "/api/runs/{run}"))
    app.include_router(reading(shared, "/api/shared/{token}", "shared_"))
    app.include_router(showing)
    app.include_router(reading(recorded, "/api/recorded/{recording}", "recorded_"))
    return app
