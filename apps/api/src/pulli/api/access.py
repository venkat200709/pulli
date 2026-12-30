import time
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import Select, select

from pulli.accounts.people import LONGEST
from pulli.accounts.roles import HOME, Right, Seat
from pulli.api.site import Services, Site, Visit
from pulli.live.rows import ExceptionRow, StackRow, WatchRow
from pulli.settings import Settings
from pulli.store import RunRow

STILL_SECONDS = 15.0
WHAT = {"run": "run", "stack": "saved stack", "watch": "watch", "exception": "exception"}
LACKS: dict[Right, str] = {
    "read": "",
    "try": "Only an Owner or an Engineer can do this",
    "build": "Only an Owner or an Engineer can do this",
    "review": "Only an Owner or a Reviewer can do this",
    "own": "Only an Owner can do this",
}
HOMES: dict[str, Select[str]] = {
    "run": select(RunRow.workspace).add_columns(RunRow.id),
    "stack": select(RunRow.workspace).join(StackRow, StackRow.run == RunRow.id).add_columns(StackRow.id),
    "watch": select(RunRow.workspace)
    .join(StackRow, StackRow.run == RunRow.id)
    .join(WatchRow, WatchRow.stack == StackRow.id)
    .add_columns(WatchRow.id),
    "exception": select(RunRow.workspace)
    .join(StackRow, StackRow.run == RunRow.id)
    .join(ExceptionRow, ExceptionRow.stack == StackRow.id)
    .add_columns(ExceptionRow.id),
}


def cookie(settings: Settings, name: str = "pulli") -> str:
    return f"__Host-{name}" if settings.public_url.startswith("https:") else name


def keep_cookie(given: Services, response: Response, name: str, value: str, seconds: int) -> None:
    secure = given.settings.public_url.startswith("https:")
    response.set_cookie(
        cookie(given.settings, name), value, max_age=seconds, path="/", httponly=True, samesite="lax", secure=secure
    )


def visitor(request: Request, proxies: int) -> str:
    passed = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if proxies and len(passed) >= proxies:
        return passed[-proxies]
    return request.client.host if request.client else "unknown"


async def person_of(request: Request, given: Services) -> tuple[int, str | None] | None:
    if given.settings.alone:
        return await given.accounts.local(), HOME
    token = request.cookies.get(cookie(given.settings))
    return await given.accounts.session(token) if token else None


async def _place(request: Request, given: Services) -> str | None:
    for kind, query in HOMES.items():
        if name := request.path_params.get(kind):
            column = query.selected_columns[1]
            async with given.store.session() as session:
                found = await session.scalar(query.where(column == name))
            if found is None:
                raise nothing(kind)
            return found
    return None


def nothing(kind: str) -> HTTPException:
    return HTTPException(404, {"message": f"There is no {WHAT[kind]} with this ID", "next_step": "Check the link."})


class Needs:
    def __init__(self, right: Right) -> None:
        self.right: Right = right

    async def _seat(self, request: Request, given: Services) -> Seat:
        found = await person_of(request, given)
        if found is None:
            raise HTTPException(401, {"message": "You are not signed in", "next_step": "Sign in with GitHub."})
        person, chosen = found
        place = await _place(request, given)
        seat = await given.accounts.seat(person, place or chosen)
        if seat is None and place is None:
            seat = await given.accounts.seat(person, None)
        if seat is None:
            kind = next((kind for kind in HOMES if kind in request.path_params), None)
            if kind:
                raise nothing(kind)
            raise HTTPException(
                403, {"message": "You are in no workspace any more", "next_step": "Ask an Owner to add you."}
            )
        if not seat.may(self.right):
            raise HTTPException(
                403, {"message": LACKS[self.right], "next_step": "Ask an Owner of this workspace for that role."}
            )
        return seat

    async def __call__(self, request: Request, given: Site) -> Seat:
        async def still() -> bool:
            try:
                await self._seat(request, given)
            except HTTPException:
                return False
            return True

        request.state.still = still
        seat = await self._seat(request, given)
        _count(given, f"person {seat.person}")
        return seat


def _count(given: Services, who: str) -> None:
    if not given.requests.allows(who):
        raise HTTPException(
            429, {"message": "Too many requests in one minute", "next_step": "Wait a minute, then try again."}
        )


def anyone(request: Request, given: Site) -> None:
    _count(given, visitor(request, given.settings.proxies))


class Tries:
    right: Right = "try"

    def __init__(self, *, strangers: bool = False) -> None:
        self.strangers = strangers

    async def __call__(self, request: Request, response: Response, given: Site) -> Visit:
        address = visitor(request, given.settings.proxies)
        if self.strangers and given.guests.welcome and await person_of(request, given) is None:
            _count(given, address)
            greet = partial(keep_cookie, given, response, "pulli", seconds=int(LONGEST.total_seconds()))
            return Visit(given, None, address, greet)
        return Visit(given, await Needs(self.right)(request, given), address)


Visitor = Annotated[Visit, Depends(Tries(strangers=True))]
Returning = Annotated[Visit, Depends(Tries())]
Trier = Annotated[Seat, Depends(Needs("try"))]
Reader = Annotated[Seat, Depends(Needs("read"))]
Builder = Annotated[Seat, Depends(Needs("build"))]
Judge = Annotated[Seat, Depends(Needs("review"))]
Owner = Annotated[Seat, Depends(Needs("own"))]
OPEN: list[Any] = [Depends(anyone)]


async def while_allowed(still: Callable[[], Awaitable[bool]], lines: AsyncIterator[str]) -> AsyncIterator[str]:
    asked = time.monotonic()
    async for line in lines:
        if time.monotonic() - asked > STILL_SECONDS:
            if not await still():
                return
            asked = time.monotonic()
        yield line
