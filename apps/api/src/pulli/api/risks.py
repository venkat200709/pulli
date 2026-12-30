from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field, StringConstraints

from pulli.accounts import feedback
from pulli.api.access import OPEN, Builder, Judge, Reader
from pulli.api.site import RunId, Site, conflict, needs_accounts
from pulli.live.exceptions import AlreadyAsked, BadDate, NotOpen, NotYours, OwnRequest, Settled
from pulli.names import RUN_ID

Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]
Id = Annotated[str, Path(pattern=RUN_ID)]
SETTLED = ("This exception is settled already", "Reload the page to see it.")


class Asked(BaseModel):
    dot: str = Field(max_length=400)
    reason: Words
    owner: int = Field(description="The member who answers for the risk")
    expires: date


class Decision(BaseModel):
    approve: bool
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class Opinion(BaseModel):
    about: feedback.About
    words: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)]


class Done(BaseModel):
    ok: Literal[True] = True


risks = APIRouter()


@risks.post("/api/stacks/{stack}/exceptions", status_code=201)
async def ask_exception(stack: RunId, said: Asked, seat: Builder, given: Site) -> Done:
    needs_accounts(given)
    row = await given.stacks.get(stack)
    if row is None:
        raise HTTPException(404, {"message": "There is no saved stack with this ID", "next_step": "Check the link."})
    owner = next((item for item in await given.accounts.members(seat.workspace) if item.person == said.owner), None)
    if owner is None:
        raise conflict("The owner of a risk has to be a member of this workspace", "Pick somebody from the list.")
    last = await given.stacks.last_checked(stack)
    try:
        await given.exceptions.ask(seat, row, last, said.dot, said.reason, owner.login, said.expires)
    except NotOpen as error:
        raise conflict("This check is not open", "Reload the page to see the stack.") from error
    except AlreadyAsked as error:
        raise conflict("Somebody asked for this exception already", "Reload the page to see it.") from error
    except BadDate as error:
        raise conflict("An exception lasts between a day and a year", "Pick another day.") from error
    return Done()


@risks.post("/api/exceptions/{exception}/decision")
async def decide_exception(exception: Id, said: Decision, seat: Judge, given: Site) -> Done:
    try:
        await given.exceptions.decide(seat, exception, said.approve, said.answer)
    except OwnRequest as error:
        raise conflict("Nobody approves their own exception", "Ask another Owner or Reviewer.") from error
    except BadDate as error:
        raise conflict("Its last day is over", "Ask for a new exception.") from error
    except Settled as error:
        raise conflict(*SETTLED) from error
    return Done()


@risks.post("/api/exceptions/{exception}/end")
async def end_exception(exception: Id, seat: Reader, given: Site) -> Done:
    try:
        await given.exceptions.end(seat, exception)
    except NotYours as error:
        raise HTTPException(
            403,
            {"message": "Only who asked for it, an Owner or a Reviewer can end it", "next_step": "Ask one of them."},
        ) from error
    except Settled as error:
        raise conflict(*SETTLED) from error
    return Done()


@risks.post("/api/runs/{run}/feedback", status_code=201)
async def give_feedback(run: RunId, said: Opinion, seat: Reader, given: Site) -> Done:
    if not given.lookups.allows(f"feedback {seat.person}"):
        raise HTTPException(429, {"message": "That was a lot of feedback", "next_step": "Wait a minute."})
    await feedback.say(given.store, seat, run, said.about, said.words)
    return Done()


@risks.post("/api/github/{repository}", dependencies=OPEN, status_code=202)
async def github_tells(repository: Id, request: Request, given: Site) -> dict[str, Any]:
    signed = request.headers.get("x-hub-signature-256", "")
    event = request.headers.get("x-github-event", "")
    if not await given.gates.hear(repository, event, await request.body(), signed):
        raise HTTPException(401, {"message": "The signature does not fit", "next_step": "Check the secret."})
    return {"ok": True}
