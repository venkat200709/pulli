import asyncio
from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from pulli.api.access import OPEN
from pulli.api.site import Site
from pulli.operations.probes import Day, Part, now, standing

WAIT_SECONDS = 3


class PartState(BaseModel):
    part: Part | Literal["database"]
    works: bool | None = Field(description="Null when nobody has looked in the last minutes")
    at: datetime | None
    days: list[Day]


class Status(BaseModel):
    at: datetime
    parts: list[PartState]


status = APIRouter(dependencies=OPEN)


@status.get("/api/status")
async def read_status(given: Site) -> Status:
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            found = await standing(given.store)
    except Exception:
        return Status(at=now(), parts=[PartState(part="database", works=False, at=now(), days=[])])
    parts = [PartState(part="database", works=True, at=now(), days=[])]
    parts += [PartState(part=item.part, works=item.works, at=item.at, days=list(item.days)) for item in found]
    return Status(at=now(), parts=parts)
