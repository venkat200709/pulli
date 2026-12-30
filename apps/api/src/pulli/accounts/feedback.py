from datetime import datetime
from typing import Literal

from sqlalchemy import func, select

from pulli.accounts.roles import Seat
from pulli.accounts.rows import FeedbackRow
from pulli.shapes import Frozen
from pulli.store import RunRow, Store

SHOWN = 200
About = Literal["code", "check", "missing", "unclear", "other"]


class Said(Frozen):
    id: int
    run: str
    request: str
    said_by: str
    about: About
    words: str
    at: datetime
    settled_at: datetime | None
    settled_by: str | None


async def say(store: Store, seat: Seat, run: str, about: About, words: str) -> None:
    async with store.session.begin() as session:
        session.add(FeedbackRow(run=run, said_by=seat.login, about=about, words=words))


async def said(store: Store, workspace: str) -> list[Said]:
    query = (
        select(FeedbackRow, RunRow.request)
        .join(RunRow, RunRow.id == FeedbackRow.run)
        .where(RunRow.workspace == workspace)
        .order_by(FeedbackRow.settled_at.is_not(None), FeedbackRow.at.desc())
        .limit(SHOWN)
    )
    async with store.session() as session:
        return [
            Said.model_validate(
                {name: getattr(row, name) for name in Said.model_fields if name != "request"} | {"request": request}
            )
            for row, request in await session.execute(query)
        ]


async def settle(store: Store, seat: Seat, feedback: int) -> bool:
    here = select(RunRow.id).where(RunRow.workspace == seat.workspace)
    query = select(FeedbackRow).where(FeedbackRow.id == feedback, FeedbackRow.run.in_(here))
    async with store.session.begin() as session:
        row = await session.scalar(query)
        if row and row.settled_at is None:
            row.settled_at, row.settled_by = await session.scalar(select(func.now())), seat.login
        return row is not None
