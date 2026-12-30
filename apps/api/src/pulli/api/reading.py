import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from functools import partial
from typing import Annotated, Literal, NamedTuple

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from pulli import events as ev
from pulli.accounts.audit import note
from pulli.accounts.roles import Seat
from pulli.actions import rounds_of
from pulli.api.access import OPEN, Builder, Reader, anyone, while_allowed
from pulli.api.site import RunId, Services, Site, conflict, missing, state_of
from pulli.atlas import Atlas, atlas
from pulli.exports.sarif import sarif
from pulli.intake import File
from pulli.library import Library
from pulli.live.events import WatchEvent
from pulli.names import RUN_ID
from pulli.recorded import Recorded, Source
from pulli.stages.prove import files_of
from pulli.state import RunState, fold
from pulli.store import Found, RunRow, Standing
from pulli.verdict import verdict

ENDED = {"run.finished", "intent.outside"}
NEVER_CHANGES = "private, max-age=31536000, immutable"
PAGE = 24
Export = Literal["evidence.zip", "report.json", "report.sarif", "report.pdf"]
EXPORTS: dict[Export, tuple[str, str]] = {
    "evidence.zip": (".zip", "application/zip"),
    "report.json": ("-report.json", "application/json"),
    "report.sarif": (".sarif", "application/sarif+json"),
    "report.pdf": (".pdf", "application/pdf"),
}
LIVE = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"}


class Listed(BaseModel):
    id: str
    request: str
    benchmark: str
    status: str
    outcome: str | None
    created_at: datetime
    states: list[Literal["holds", "open", "unproven"]]
    missing: int
    round: int


class RunList(BaseModel):
    runs: list[Listed]
    next: str | None


class Share(BaseModel):
    token: str | None


listing = APIRouter()


def _listed(row: RunRow, standing: Standing) -> Listed:
    return Listed.model_validate(
        {
            "id": row.id,
            "request": row.request,
            "benchmark": row.benchmark,
            "status": row.status,
            "outcome": row.outcome,
            "created_at": row.created_at,
            "states": standing.states,
            "missing": standing.missing,
            "round": standing.round,
        }
    )


@listing.get("/api/runs")
async def list_runs(
    seat: Reader,
    given: Site,
    words: Annotated[str, StringConstraints(max_length=200)] = "",
    found: Found | None = None,
    before: Annotated[str | None, Query(pattern=RUN_ID)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = PAGE,
) -> RunList:
    rows = await given.store.runs(seat.workspace, words.split()[:8], found, before, limit + 1)
    shown = rows[:limit]
    standings = await given.store.standings([row.id for row in shown])
    return RunList(
        runs=[_listed(row, standings.get(row.id, Standing([]))) for row in shown],
        next=shown[-1].id if len(rows) > limit else None,
    )


@listing.get("/api/runs/{run}/share")
async def read_share(run: RunId, seat: Reader, given: Site) -> Share:
    return Share(token=await given.store.shared_as(run))


@listing.post("/api/runs/{run}/share", status_code=201)
async def share_run(run: RunId, seat: Builder, given: Site) -> Share:
    if await given.store.run(run) is None:
        raise missing()
    return Share(token=await given.store.share(run, lambda session: note(session, seat, "run.shared", run)))


@listing.delete("/api/runs/{run}/share")
async def stop_sharing(run: RunId, seat: Builder, given: Site) -> Share:
    await given.store.unshare(run, lambda session: note(session, seat, "run.unshared", run))
    return Share(token=None)


class Guest(NamedTuple):
    run: str
    seat: Seat | None
    source: Source
    told: str | None


async def here(run: RunId, seat: Reader, given: Site) -> Guest:
    return Guest(run, seat, given.store, seat.workspace)


async def shared(
    token: Annotated[str, Path(pattern=r"^[\w-]{32}$")], request: Request, given: Site, _: None = Depends(anyone)
) -> Guest:
    async def still() -> bool:
        return await given.store.shared(token) is not None

    run = await given.store.shared(token)
    if run is None:
        raise HTTPException(404, {"message": "This link does not work any more", "next_step": "Ask for a new one."})
    request.state.still = still
    row = await given.store.run(run)
    return Guest(run, None, given.store, row.workspace if row else None)


async def recorded(
    recording: Annotated[str, Path(pattern=RUN_ID)], request: Request, given: Site, _: None = Depends(anyone)
) -> Guest:
    async def still() -> bool:
        return True

    request.state.still = still
    return Guest(recording, None, given.shelf, None)


class Recording(Listed):
    shows: str = Field(description="Why this run is worth a look")
    seconds: int = Field(description="How long the run really took")
    model: str


showing = APIRouter(dependencies=OPEN)


def _shown(item: Recorded) -> Recording:
    state = item.state
    judged = state.standing.judged
    return Recording.model_validate(
        {
            "id": item.id,
            "request": state.request,
            "benchmark": state.benchmark,
            "status": "finished",
            "outcome": state.outcome,
            "created_at": item.started,
            "states": [dot.state for dot in judged.dots] if judged else ["unproven"] * len(state.dots or ()),
            "missing": len(judged.losses) if judged else 0,
            "round": state.current,
            "shows": item.shows,
            "seconds": item.seconds,
            "model": item.model,
        }
    )


@showing.get("/api/recorded")
async def list_recorded(given: Site) -> list[Recording]:
    return [_shown(item) for item in given.shelf.runs]


def _drawn(
    kept: Export, library: Library, state: RunState, events: list[ev.Event], told: bytes, bundle: bytes
) -> bytes:
    from pulli.exports.pdf import pdf

    code = files_of(state)
    files = [File(name=name, text=text) for name, text in code.items()]
    found = verdict(library, state, json.loads(told), files, events)
    if kept == "report.sarif":
        return sarif(library, found.benchmark, [("", found, code)])
    return pdf(library, found, bundle, code, rounds_of(state))


def reading(guest: Callable[..., Awaitable[Guest]], prefix: str, named: str = "") -> APIRouter:
    router = APIRouter(prefix=prefix)

    @router.get("/log", name=f"{named}run_log", operation_id=f"{named}run_log")
    async def run_log(given: Site, of: Guest = Depends(guest)) -> list[ev.Event]:
        events = await of.source.events(of.run)
        if not events:
            raise missing()
        return events

    @router.get("/stream", response_class=StreamingResponse, operation_id=f"{named}run_stream")
    async def run_stream(
        given: Site,
        request: Request,
        of: Guest = Depends(guest),
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[int | None, Header(ge=0)] = None,
    ) -> StreamingResponse:
        if not await of.source.events(of.run):
            raise missing()
        lines = _stream(given, of, last_event_id if last_event_id is not None else after)
        return StreamingResponse(
            while_allowed(request.state.still, lines), media_type="text/event-stream", headers=LIVE
        )

    @router.get("/map/{number}", operation_id=f"{named}run_map")
    async def run_map(
        number: Annotated[int, Path(ge=0, le=9)], response: Response, given: Site, of: Guest = Depends(guest)
    ) -> Atlas:
        state = await state_of(of.source, of.run)
        item = state.rounds[number] if number < len(state.rounds) else None
        if item is None or item.plan is None or item.judged is None:
            raise conflict("There is no map of this round", "Only code that Terraform could plan and check has one.")
        body = await of.source.fetch(of.run, item.plan)
        if body is None:
            raise missing()
        dots = (*item.judged.dots, *item.newcomer_results)
        response.headers["Cache-Control"] = NEVER_CHANGES
        return await asyncio.to_thread(lambda: atlas(json.loads(body), dots))

    @router.get("/{kept}", operation_id=f"{named}download")
    async def download(kept: Export, given: Site, of: Guest = Depends(guest)) -> Response:
        run = of.run
        events = await of.source.events(run)
        if not events:
            raise missing()
        state = fold(run, (event.payload for event in events))
        if state.proof is None:
            raise conflict("The report is not ready yet", "Wait for the run to finish.")
        bundle, told = [await of.source.fetch(run, digest) for digest in (state.proof.bundle, state.proof.report)]
        if bundle is None or told is None:
            raise missing()
        if of.told:
            async with given.store.session.begin() as session:
                note(session, of.seat or of.told, "run.downloaded", run, {"file": kept})
        name, kind = EXPORTS[kept]
        headers = {"Content-Disposition": f'attachment; filename="pulli-{run}{name}"'}
        if kept == "evidence.zip":
            return Response(bundle, media_type=kind, headers=headers)
        if kept == "report.json":
            return Response(told, media_type=kind, headers=headers)
        if any(dot.control not in given.library.controls for dot in state.dots or ()):
            raise conflict("This run is older than Pulli's checks", "Download everything instead, it holds the same.")
        async with given.drawing:
            body = await asyncio.to_thread(_drawn, kept, given.library, state, events, told, bundle)
        return Response(body, media_type=kind, headers=headers)

    return router


def as_line(event: ev.Event | WatchEvent) -> str:
    body = json.dumps(event.model_dump(mode="json"), separators=(",", ":"), ensure_ascii=False)
    return f"id: {event.seq}\ndata: {body}\n\n"


async def _stream(given: Services, of: Guest, after: int) -> AsyncIterator[str]:
    yield "retry: 1000\n\n"
    async for event in given.hub.follow(of.run, partial(of.source.events, of.run), after):
        if event is None:
            yield ": still here\n\n"
            continue
        yield as_line(event)
        if event.payload.type in ENDED:
            yield "event: end\ndata: {}\n\n"
            return
