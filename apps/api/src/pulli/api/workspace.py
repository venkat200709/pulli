import re
from collections.abc import Awaitable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from pulli.accounts import feedback
from pulli.accounts import work as jobs
from pulli.accounts.audit import Entry, entries, note
from pulli.accounts.feedback import Said
from pulli.accounts.github import GitHubDown
from pulli.accounts.keeping import Export, StillBusy, set_webhook
from pulli.accounts.people import LastOwner, Member, NoSuchMember, TooMany
from pulli.accounts.roles import Role, Seat
from pulli.accounts.work import Work
from pulli.api.access import Judge, Owner, Reader
from pulli.api.site import Services, Site, conflict, needs_accounts
from pulli.live.exceptions import Accepted
from pulli.live.gates import Full, NotYet
from pulli.live.outward import NotAllowed, NotDelivered, host_of, readable, send
from pulli.names import RUN_ID
from pulli.settings import Hearing

LOGIN = re.compile(r"@?([A-Za-z\d](?:[A-Za-z\d]|-(?=[A-Za-z\d])){0,38})")
PAGE = 50
BUSY = "Something in this workspace is still going on"
Id = Annotated[str, Path(pattern=RUN_ID)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class Connected(BaseModel):
    id: str
    name: str
    address: str | None = Field(description="Where GitHub sends its messages. Only an Owner sees it")
    secret: str | None
    heard_at: datetime | None


class WorkspaceView(BaseModel):
    id: str
    name: str
    role: Role
    members: list[Member]
    webhook: str | None = Field(description="Only the host. The rest of the address can be a secret")
    keep_days: int | None
    repositories: list[Connected]
    hearing: Hearing = Field(description="How gate results arrive: Pulli asks GitHub, or GitHub tells Pulli")


class Named(BaseModel):
    name: Name


class Added(BaseModel):
    login: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    role: Role


class NewRole(BaseModel):
    role: Role


class NewRepository(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=140, pattern=r"^[\w.-]+/[\w.-]+$")]


class NewWebhook(BaseModel):
    url: str = Field(max_length=500)


class Keep(BaseModel):
    days: int | None = Field(ge=1, le=3650)


class Sure(BaseModel):
    name: str = Field(max_length=100)


class Gone(BaseModel):
    workspace: bool = Field(description="False for the first workspace. It stays, and is empty")


class AuditPage(BaseModel):
    entries: list[Entry]
    next: int | None


class Opened(BaseModel):
    workspace: str


workspace = APIRouter(prefix="/api/workspace")


def _site(given: Services) -> str:
    return given.settings.public_url.rstrip("/")


async def _view(given: Services, seat: Seat) -> WorkspaceView:
    now = await given.accounts.seat(seat.person, seat.workspace) or seat
    webhook, keep_days = await given.accounts.settings_of(seat.workspace)
    shows, site = seat.may("own") and given.gates.hearing == "is told", _site(given)
    return WorkspaceView(
        id=now.workspace,
        name=now.workspace_name,
        role=now.role,
        members=await given.accounts.members(now.workspace),
        webhook=host_of(webhook) if webhook else None,
        keep_days=keep_days,
        hearing=given.gates.hearing,
        repositories=[
            Connected(
                id=item.id,
                name=item.name,
                address=f"{site}/api/github/{item.id}" if shows else None,
                secret=item.secret if shows else None,
                heard_at=item.heard_at,
            )
            for item in await given.gates.listed(now.workspace)
        ],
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
    needs_accounts(given)
    return Opened(workspace=await given.accounts.open(seat, said.name))


@workspace.post("/members", status_code=201)
async def add_member(said: Added, seat: Owner, given: Site) -> WorkspaceView:
    needs_accounts(given)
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
    needs_accounts(given)
    try:
        await given.accounts.remove(seat, seat.person)
    except (LastOwner, NoSuchMember) as error:
        raise _refused(error) from error
    return {"ok": True}


@workspace.get("/audit")
async def audit_log(seat: Judge, given: Site, before: Annotated[int | None, Query(ge=1)] = None) -> AuditPage:
    found = await entries(given.store, seat.workspace, before, PAGE + 1)
    return AuditPage(entries=found[:PAGE], next=found[PAGE - 1].id if len(found) > PAGE else None)


@workspace.post("/repositories", status_code=201)
async def connect_repository(said: NewRepository, seat: Owner, given: Site) -> WorkspaceView:
    try:
        await given.gates.connect(seat, said.name)
    except NotYet as error:
        raise conflict(
            "Repositories cannot be connected here yet",
            "Whoever runs Pulli can try it with PULLI_UNFINISHED=github-webhook.",
        ) from error
    except Full as error:
        raise conflict("This workspace is connected to many repositories already", "Disconnect one first.") from error
    return await _view(given, seat)


@workspace.delete("/repositories/{repository}")
async def disconnect_repository(repository: Id, seat: Owner, given: Site) -> WorkspaceView:
    await given.gates.disconnect(seat, repository)
    return await _view(given, seat)


@workspace.put("/webhook")
async def change_webhook(said: NewWebhook, seat: Owner, given: Site) -> WorkspaceView:
    url = None
    if said.url:
        body: dict[str, object] = {
            "text": f"Pulli can reach you here. It writes when a line opens. {_site(given)}/live"
        }
        try:
            url = readable(said.url, not given.settings.signs_in)
            await send(url, body, not given.settings.signs_in)
        except (NotAllowed, NotDelivered) as error:
            raise HTTPException(
                422, {"message": str(error), "next_step": "Check the address. Pulli kept the one from before."}
            ) from error
    await set_webhook(given.store, seat, url, host_of(url) if url else "")
    return await _view(given, seat)


@workspace.put("/keep")
async def change_keeping(said: Keep, seat: Owner, given: Site) -> WorkspaceView:
    await given.keeping.keep_for(seat, said.days)
    return await _view(given, seat)


@workspace.get("/export.zip")
async def export(seat: Owner, given: Site) -> StreamingResponse:
    async with given.store.session.begin() as session:
        note(session, seat, "workspace.exported", seat.workspace_name)
    headers = {"Content-Disposition": 'attachment; filename="pulli-workspace.zip"', "Cache-Control": "no-store"}
    return StreamingResponse(
        Export(given.store, seat.workspace).stream(), media_type="application/zip", headers=headers
    )


@workspace.delete("")
async def delete_workspace(said: Sure, seat: Owner, given: Site) -> Gone:
    if said.name != seat.workspace_name:
        raise conflict("This is not the name of the workspace", "Write its name to delete everything in it.")
    try:
        return Gone(workspace=await given.keeping.delete_workspace(seat))
    except StillBusy as error:
        raise conflict(BUSY, "Wait for the runs to end, and stop every watch.") from error


@workspace.get("/exceptions")
async def list_exceptions(seat: Reader, given: Site) -> list[Accepted]:
    return await given.exceptions.of_workspace(seat.workspace)


@workspace.get("/feedback")
async def list_feedback(seat: Judge, given: Site) -> list[Said]:
    return await feedback.said(given.store, seat.workspace)


@workspace.post("/feedback/{number}/settle")
async def settle_feedback(number: int, seat: Judge, given: Site) -> list[Said]:
    if not await feedback.settle(given.store, seat, number):
        raise HTTPException(404, {"message": "There is no such feedback", "next_step": "Reload the page."})
    return await feedback.said(given.store, seat.workspace)


@workspace.get("/work")
async def list_work(seat: Owner, given: Site) -> Work:
    return await jobs.work(given.store, seat.workspace)


async def _with_work(given: Services, seat: Seat, change: Awaitable[None]) -> Work:
    try:
        await change
    except jobs.NoSuchWork as error:
        raise HTTPException(
            404, {"message": "This work is not waiting for anybody", "next_step": "Reload the page."}
        ) from error
    return await jobs.work(given.store, seat.workspace)


@workspace.post("/work/{job}/again")
async def try_again(job: int, seat: Owner, given: Site) -> Work:
    return await _with_work(given, seat, jobs.again(given.store, given.jobs, seat, job))


@workspace.delete("/work/{job}")
async def drop_work(job: int, seat: Owner, given: Site) -> Work:
    return await _with_work(given, seat, jobs.drop(given.store, seat, job))
