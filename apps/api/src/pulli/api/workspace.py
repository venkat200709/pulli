import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, StringConstraints

from pulli.accounts.audit import Entry, entries
from pulli.accounts.github import GitHubDown
from pulli.accounts.people import LastOwner, Member, NoSuchMember, TooMany
from pulli.accounts.roles import Role, Seat
from pulli.api.access import Judge, Owner, Reader
from pulli.api.site import Services, Site, conflict

LOGIN = re.compile(r"@?([A-Za-z\d](?:[A-Za-z\d]|-(?=[A-Za-z\d])){0,38})")
PAGE = 50
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class WorkspaceView(BaseModel):
    id: str
    name: str
    role: Role
    members: list[Member]


class Named(BaseModel):
    name: Name


class Added(BaseModel):
    login: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    role: Role


class NewRole(BaseModel):
    role: Role


class AuditPage(BaseModel):
    entries: list[Entry]
    next: int | None


class Opened(BaseModel):
    workspace: str


workspace = APIRouter(prefix="/api/workspace")


async def _view(given: Services, seat: Seat) -> WorkspaceView:
    now = await given.accounts.seat(seat.person, seat.workspace) or seat
    return WorkspaceView(
        id=now.workspace,
        name=now.workspace_name,
        role=now.role,
        members=await given.accounts.members(now.workspace),
    )


@workspace.get("")
async def read_workspace(seat: Reader, given: Site) -> WorkspaceView:
    return await _view(given, seat)


@workspace.put("")
async def rename_workspace(said: Named, seat: Owner, given: Site) -> WorkspaceView:
    await given.accounts.rename(seat, said.name)
    return await _view(given, seat)


@workspace.post("/new", status_code=201)
async def open_workspace(said: Named, seat: Owner, given: Site) -> Opened:
    _needs_accounts(given)
    return Opened(workspace=await given.accounts.open(seat, said.name))


def _needs_accounts(given: Services) -> None:
    if not given.settings.signs_in:
        raise conflict("This Pulli runs for one person", "Switch on sign-in with GitHub to work with others.")


@workspace.post("/members", status_code=201)
async def add_member(said: Added, seat: Owner, given: Site) -> WorkspaceView:
    _needs_accounts(given)
    named = LOGIN.fullmatch(said.login)
    if not named:
        raise HTTPException(
            422, {"message": "This is not a GitHub name", "next_step": "Write it as in github.com/name."}
        )
    if not given.lookups.allows(str(seat.person)):
        raise HTTPException(429, {"message": "Too many names in one minute", "next_step": "Wait a minute."})
    try:
        profile = await given.github.named(named[1], given.settings.github_token.get_secret_value())
    except GitHubDown as error:
        raise HTTPException(502, {"message": str(error), "next_step": "Try again in a few minutes."}) from error
    if profile is None:
        raise HTTPException(
            422, {"message": f"GitHub knows nobody called {named[1]}", "next_step": "Check the spelling."}
        )
    try:
        await given.accounts.add(seat, profile, said.role)
    except TooMany as error:
        raise conflict("This workspace is full", "Remove somebody first.") from error
    return await _view(given, seat)


def _refused(error: Exception) -> HTTPException:
    if isinstance(error, LastOwner):
        return conflict("A workspace needs an Owner who has signed in", "Make somebody else an Owner first.")
    return HTTPException(404, {"message": "This person is not in the workspace", "next_step": "Reload the page."})


@workspace.put("/members/{person}")
async def change_role(person: int, said: NewRole, seat: Owner, given: Site) -> WorkspaceView:
    try:
        await given.accounts.change_role(seat, person, said.role)
    except (LastOwner, NoSuchMember) as error:
        raise _refused(error) from error
    return await _view(given, seat)


@workspace.delete("/members/{person}")
async def remove_member(person: int, seat: Owner, given: Site) -> WorkspaceView:
    try:
        await given.accounts.remove(seat, person)
    except (LastOwner, NoSuchMember) as error:
        raise _refused(error) from error
    return await _view(given, seat)


@workspace.post("/leave")
async def leave(seat: Reader, given: Site) -> dict[str, bool]:
    _needs_accounts(given)
    try:
        await given.accounts.remove(seat, seat.person)
    except (LastOwner, NoSuchMember) as error:
        raise _refused(error) from error
    return {"ok": True}


@workspace.get("/audit")
async def audit_log(seat: Judge, given: Site, before: Annotated[int | None, Query(ge=1)] = None) -> AuditPage:
    found = await entries(given.store, seat.workspace, before, PAGE + 1)
    return AuditPage(entries=found[:PAGE], next=found[PAGE - 1].id if len(found) > PAGE else None)
