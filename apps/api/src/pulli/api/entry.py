import base64
import json
import logging
import re
import secrets
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, StringConstraints

from pulli.accounts.github import GitHubDown, NotSignedIn
from pulli.accounts.people import LONGEST, LastOwner, NoOwner, NotInvited, Workspace
from pulli.accounts.roles import Right, Role
from pulli.api.access import OPEN, cookie, keep_cookie, person_of, visitor
from pulli.api.site import Services, Site, conflict

log = logging.getLogger("pulli.api")

DOOR_SECONDS = 600
INSIDE = re.compile(r"/(?![/\\])[^\x00-\x20\\]{0,500}")
Problem = Literal["not-invited", "no-owner", "refused", "old", "down", "busy"]


class Trial(BaseModel):
    each: int = Field(description="Live runs that one visitor may start in a day")
    left: int = Field(description="How many of them are left today, in UTC")
    model_at: str | None = Field(description="The host that reads what a visitor writes, when the model is not here")


class Me(BaseModel):
    sign_in: bool = Field(description="False when this Pulli runs for one person on their own computer")
    login: str | None
    name: str | None
    person: int | None
    workspace: str | None
    workspace_name: str | None
    role: Role | None
    rights: list[Right]
    workspaces: list[Workspace]
    trial: Trial | None = Field(description="Set for somebody who tries Pulli without an account")


class Whereto(BaseModel):
    workspace: Annotated[str, StringConstraints(max_length=40)]


class Leaving(BaseModel):
    everywhere: bool = False


entry = APIRouter(dependencies=OPEN)


def _inside(path: str) -> str:
    return path if INSIDE.fullmatch(path) else "/"


def _drop(given: Services, response: Response, name: str) -> None:
    keep_cookie(given, response, name, "", 0)


def _back(given: Services) -> str:
    return f"{given.settings.public_url.rstrip('/')}/api/sign-in/done"


def _turned_away(problem: Problem) -> RedirectResponse:
    return RedirectResponse(f"/sign-in?{urlencode({'problem': problem})}", 303)


def _needs_sign_in(given: Services) -> None:
    if not given.settings.signs_in:
        raise HTTPException(
            404, {"message": "Sign-in is off", "next_step": "This Pulli runs for one person on their own computer."}
        )


async def _trial(request: Request, given: Services) -> Trial:
    left = await given.guests.left(visitor(request, given.settings.proxies))
    return Trial(
        each=given.guests.each,
        left=left if await given.budget.pays_a_run() else 0,
        model_at=urlsplit(given.settings.openai_url).hostname if given.settings.model_host == "openai" else None,
    )


@entry.get("/api/me")
async def me(request: Request, given: Site) -> Me:
    found = await person_of(request, given)
    seat = None
    if found:
        person, chosen = found
        seat = await given.accounts.seat(person, chosen) or await given.accounts.seat(person, None)
    trying = seat.guest if seat else given.guests.welcome
    named = given.settings.signs_in and not trying
    return Me(
        sign_in=given.settings.signs_in,
        login=seat.login if seat and named else None,
        name=seat.name if seat and named else None,
        person=seat.person if seat else None,
        workspace=seat.workspace if seat else None,
        workspace_name=seat.workspace_name if seat else None,
        role=seat.role if seat else None,
        rights=sorted(seat.rights) if seat else ["try"] if trying else [],
        workspaces=await given.accounts.workspaces(seat.person) if seat and named else [],
        trial=await _trial(request, given) if trying else None,
    )


@entry.get("/api/sign-in", response_class=RedirectResponse, status_code=303)
async def sign_in(request: Request, given: Site, then: Annotated[str, Query(max_length=600)] = "/") -> Response:
    _needs_sign_in(given)
    if not given.doors.allows(visitor(request, given.settings.proxies)):
        return _turned_away("busy")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    kept = base64.urlsafe_b64encode(json.dumps([state, verifier, _inside(then)]).encode()).decode()
    response = RedirectResponse(given.github.door(_back(given), state, verifier), 303)
    keep_cookie(given, response, "pulli-door", kept, DOOR_SECONDS)
    return response


def _door(kept: str | None) -> tuple[str, str, str] | None:
    try:
        state, verifier, then = json.loads(base64.urlsafe_b64decode(kept or ""))
    except (ValueError, TypeError):
        return None
    return str(state), str(verifier), _inside(str(then))


@entry.get("/api/sign-in/done", response_class=RedirectResponse, status_code=303)
async def signed_in(
    request: Request,
    given: Site,
    code: Annotated[str, Query(max_length=200)] = "",
    state: Annotated[str, Query(max_length=200)] = "",
) -> Response:
    _needs_sign_in(given)
    door = _door(request.cookies.get(cookie(given.settings, "pulli-door")))
    if not given.doors.allows(visitor(request, given.settings.proxies)):
        return _turned_away("busy")
    if door is None or not state or not secrets.compare_digest(door[0].encode(), state.encode()):
        return _turned_away("old")
    try:
        if not code:
            raise NotSignedIn
        profile = await given.github.signed_in(code, _back(given), door[1])
        token = await given.accounts.sign_in(profile, given.settings.owns_home(profile.login))
    except NotSignedIn:
        response = _turned_away("refused")
    except NotInvited:
        response = _turned_away("not-invited")
    except NoOwner:
        response = _turned_away("no-owner")
    except GitHubDown as error:
        log.warning("GitHub did not help with a sign-in", extra={"fields": {"error": str(error)}})
        response = _turned_away("down")
    else:
        response = RedirectResponse(door[2], 303)
        keep_cookie(given, response, "pulli", token, int(LONGEST.total_seconds()))
    _drop(given, response, "pulli-door")
    return response


@entry.post("/api/sign-out")
async def sign_out(said: Leaving, request: Request, response: Response, given: Site) -> dict[str, bool]:
    _needs_sign_in(given)
    if token := request.cookies.get(cookie(given.settings)):
        await given.accounts.sign_out(token, said.everywhere)
    _drop(given, response, "pulli")
    return {"ok": True}


@entry.delete("/api/me")
async def forget_me(request: Request, response: Response, given: Site) -> dict[str, bool]:
    _needs_sign_in(given)
    found = await person_of(request, given)
    if found is None:
        raise HTTPException(401, {"message": "You are not signed in", "next_step": "Sign in with GitHub."})
    try:
        await given.accounts.forget(found[0])
    except LastOwner as error:
        raise conflict(
            f"You are the only Owner of {error}",
            "Make somebody else an Owner, or delete that workspace first.",
        ) from error
    _drop(given, response, "pulli")
    return {"ok": True}


@entry.post("/api/me/workspace")
async def turn_to(said: Whereto, request: Request, given: Site) -> dict[str, bool]:
    found = await person_of(request, given)
    if found is None or await given.accounts.seat(found[0], said.workspace) is None:
        raise HTTPException(404, {"message": "You are not in this workspace", "next_step": "Reload the page."})
    await given.accounts.turn_to(request.cookies.get(cookie(given.settings), ""), said.workspace)
    return {"ok": True}
