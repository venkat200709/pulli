from collections.abc import Mapping
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pulli.accounts.roles import Seat
from pulli.accounts.rows import AuditRow
from pulli.shapes import Frozen
from pulli.store import Store

Action = Literal[
    "workspace.opened",
    "workspace.renamed",
    "member.added",
    "member.role",
    "member.removed",
    "run.shared",
    "run.unshared",
    "run.downloaded",
    "run.deleted",
    "repository.connected",
    "repository.disconnected",
    "webhook.changed",
    "webhook.removed",
    "exception.asked",
    "exception.approved",
    "exception.declined",
    "exception.ended",
    "workspace.exported",
    "workspace.keeps",
    "workspace.emptied",
    "workspace.deleted",
]
BY_LINK = "somebody with the link"


class Entry(Frozen):
    id: int
    at: datetime
    who: str
    action: str
    subject: str
    details: dict[str, str | int | None]


def note(
    session: AsyncSession,
    seat: Seat | str,
    action: Action,
    subject: str,
    details: Mapping[str, str | int | None] | None = None,
) -> None:
    signed = isinstance(seat, Seat)
    session.add(
        AuditRow(
            workspace=seat.workspace if signed else seat,
            actor=seat.person if signed else None,
            who=seat.login if signed else BY_LINK,
            action=action,
            subject=subject,
            details=dict(details or {}),
        )
    )


async def entries(store: Store, workspace: str, before: int | None, limit: int) -> list[Entry]:
    query = select(AuditRow).where(AuditRow.workspace == workspace).order_by(AuditRow.id.desc()).limit(limit)
    if before:
        query = query.where(AuditRow.id < before)
    async with store.session() as session:
        return [Entry.model_validate(row, from_attributes=True) for row in await session.scalars(query)]
