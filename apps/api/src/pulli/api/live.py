from collections.abc import AsyncIterator
from datetime import datetime
from functools import partial
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from pulli.api.access import Builder, Reader, while_allowed
from pulli.api.reading import LIVE, as_line
from pulli.api.site import Created, RunId, Services, Site, begin, conflict, missing, to_repair
from pulli.live.emulators import EmulatorName, chosen, untried
from pulli.live.events import StackChecked, StackEvent, StackPayload, WatchAsked, WatchEvent
from pulli.live.matching import About
from pulli.live.news import Touch, newest_only, touched, when
from pulli.live.rows import StackRow, WatchRow
from pulli.live.stacks import CHECKS, NotSavable, Standing
from pulli.live.watches import Busy
from pulli.queue import STACKS, WATCHES, enqueue

live = APIRouter()


class Stack(BaseModel):
    id: str
    run: str
    name: str
    benchmark: str
    states: list[Literal["holds", "open", "unproven"]]
    missing: int
    valid: bool
    closed: bool
    saved_at: datetime
    checked_at: datetime
    tools: dict[str, str]
    last: StackPayload = Field(description="The newest thing that happened to this stack")
    watch: str | None


class Signal(BaseModel):
    id: int
    source: str
    title: str
    link: str
    at: datetime
    published: bool = Field(description="False when the source gave no date, so the time is when Pulli found it")
    summary: str | None
    summary_by: str | None
    touches: list[Touch]


class SourceState(BaseModel):
    name: str
    title: str
    page: str
    every_minutes: int
    trouble: str | None
    checked_at: datetime | None
    worked_at: datetime | None


class LiveView(BaseModel):
    reading: bool = Field(description="False when reading the news is switched off")
    stacks: list[Stack]
    signals: list[Signal]
    sources: list[SourceState]


class StackView(BaseModel):
    stack: Stack
    log: list[StackEvent]
    buckets: list[str]
    emulator: EmulatorName
    untried: list[str] = Field(description="Kinds of resource that nobody has tried on the emulator")


class Kept(BaseModel):
    stack: str | None


class Started(BaseModel):
    watch: str


class Wish(BaseModel):
    wish: Literal["make_public", "put_back", "stop"]
    resource: str | None = Field(default=None, max_length=300)


async def _stack(given: Services, stack: str) -> StackRow:
    row = await given.stacks.get(stack)
    if row is None:
        raise HTTPException(404, {"message": "There is no saved stack with this ID", "next_step": "Check the link."})
    return row


def _shown(row: StackRow, last: StackPayload, watch: str | None) -> Stack:
    standing = Standing.model_validate(row.standing)
    return Stack(
        id=row.id,
        run=row.run,
        name=row.name,
        benchmark=row.benchmark,
        states=list(standing.states),
        missing=standing.missing,
        valid=standing.valid,
        closed=standing.closed,
        saved_at=row.saved_at,
        checked_at=row.checked_at,
        tools={name: version for name, version in row.tools.items() if name != CHECKS},
        last=last,
        watch=watch,
    )


def _buckets(log: list[StackEvent]) -> list[str]:
    checked = next(event.payload for event in reversed(log) if isinstance(event.payload, StackChecked))
    return sorted({dot.resource for dot in checked.dots if dot.resource.startswith("aws_s3_bucket.")})


@live.get("/api/stacks")
async def live_view(seat: Reader, given: Site) -> LiveView:
    rows = await given.stacks.all(seat.workspace)
    last = await given.stacks.newest([row.id for row in rows])
    watching = {row.stack: row.id for row in await given.watches.running()}
    known = await given.news.known()
    signals = newest_only(await given.news.signals())
    return LiveView(
        reading=given.settings.news,
        stacks=[_shown(row, last[row.id], watching.get(row.id)) for row in rows],
        signals=[
            Signal(
                id=item.id,
                source=item.source,
                title=item.title,
                link=item.link,
                at=when(item),
                published=item.published_at is not None,
                summary=item.summary,
                summary_by=item.summary_by,
                touches=touched(given.library, About.model_validate(item.facts), rows),
            )
            for item in signals
        ],
        sources=[
            SourceState(
                name=name,
                title=source.title,
                page=source.page,
                every_minutes=source.every // 60,
                trouble=known[name].trouble,
                checked_at=known[name].checked_at,
                worked_at=known[name].worked_at,
            )
            for name, source in given.news.sources.items()
        ],
    )


@live.get("/api/runs/{run}/stack")
async def read_saved(run: RunId, seat: Reader, given: Site) -> Kept:
    return Kept(stack=await given.stacks.saved_as(run))


@live.post("/api/runs/{run}/stack", status_code=201)
async def save_run(run: RunId, seat: Builder, given: Site) -> Kept:
    if await given.store.run(run) is None:
        raise missing()
    try:
        return Kept(stack=await given.stacks.save(run))
    except NotSavable as error:
        raise conflict(
            "Only a finished run with checked code can be saved", "Wait for the run to end, or continue it."
        ) from error


@live.get("/api/stacks/{stack}")
async def read_stack(stack: RunId, seat: Reader, given: Site) -> StackView:
    row = await _stack(given, stack)
    log = await given.stacks.log(stack)
    watch = next((item.id for item in await given.watches.running() if item.stack == stack), None)
    return StackView(
        stack=_shown(row, log[-1].payload, watch),
        log=log,
        buckets=_buckets(log),
        emulator=(name := chosen(given.settings).name),
        untried=untried(given.library, name, row.facts["kinds"]),
    )


@live.delete("/api/stacks/{stack}")
async def remove_stack(stack: RunId, seat: Builder, given: Site) -> Kept:
    await given.stacks.remove(stack)
    for row in await given.watches.running():
        if row.stack == stack:
            await given.watches.add(row.id, WatchAsked(wish="stop"))
    return Kept(stack=None)


@live.post("/api/stacks/{stack}/check", status_code=202)
async def check_stack(stack: RunId, seat: Builder, given: Site) -> Kept:
    await _stack(given, stack)
    await enqueue(given.jobs, stack, STACKS)
    return Kept(stack=stack)


@live.post("/api/stacks/{stack}/repair", status_code=201)
async def repair_stack(stack: RunId, seat: Builder, given: Site) -> Created:
    row = await _stack(given, stack)
    state = await given.stacks.run_of(row.run)
    if Standing.model_validate(row.standing).closed or not state.standing.code:
        raise conflict("The line of this stack is closed", "Reload the page to see it.")
    return await begin(given, seat, to_repair(state, state.standing.code))


@live.post("/api/stacks/{stack}/watch", status_code=201)
async def watch_stack(stack: RunId, seat: Builder, given: Site) -> Started:
    row = await _stack(given, stack)
    if not row.standing["valid"]:
        raise conflict("Terraform does not accept this code any more", "Close its line first, then watch it.")
    try:
        watch = await given.watches.start(stack, given.settings.watches)
    except Busy as error:
        raise conflict(
            "Another stack is being watched, and each watch can take up to 4 GB of memory",
            "Stop the other watch first.",
        ) from error
    await enqueue(given.jobs, watch, WATCHES)
    return Started(watch=watch)


async def _watch(given: Services, watch: str) -> WatchRow:
    row = await given.watches.get(watch)
    if row is None:
        raise HTTPException(404, {"message": "There is no watch with this ID", "next_step": "Start a new one."})
    return row


@live.post("/api/watches/{watch}/wish", status_code=202)
async def wish(watch: RunId, said: Wish, seat: Builder, given: Site) -> Started:
    row = await _watch(given, watch)
    if row.ended_at:
        raise conflict("This watch has ended", "Start a new one.")
    if said.wish == "make_public" and said.resource not in _buckets(await given.stacks.log(row.stack)):
        raise conflict("There is no such bucket in this stack", "Reload the page to see the stack.")
    await given.watches.add(watch, WatchAsked(wish=said.wish, resource=said.resource))
    return Started(watch=watch)


@live.get("/api/watches/{watch}/log")
async def watch_log(watch: RunId, seat: Reader, given: Site) -> list[WatchEvent]:
    await _watch(given, watch)
    return await given.watches.log(watch)


@live.get("/api/watches/{watch}/stream", response_class=StreamingResponse)
async def watch_stream(
    watch: RunId,
    seat: Reader,
    request: Request,
    given: Site,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> StreamingResponse:
    await _watch(given, watch)
    lines = _stream(given, watch, last_event_id if last_event_id is not None else after)
    return StreamingResponse(while_allowed(request.state.still, lines), media_type="text/event-stream", headers=LIVE)


async def _stream(given: Services, watch: str, after: int) -> AsyncIterator[str]:
    yield "retry: 1000\n\n"
    async for event in given.hub.follow(watch, partial(given.watches.log, watch), after):
        if event:
            yield as_line(event)
            if event.payload.type == "watch.ended":
                yield "event: end\ndata: {}\n\n"
                return
            continue
        await given.watches.seen(watch)
        row = await given.watches.get(watch)
        looked = row.looked_at.isoformat() if row and row.looked_at else ""
        yield f"event: looked\ndata: {looked}\n\n"
