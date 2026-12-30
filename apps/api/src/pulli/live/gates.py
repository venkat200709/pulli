import hashlib
import hmac
import json
import secrets
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from pulli.accounts.audit import note
from pulli.accounts.roles import Seat
from pulli.live.rows import RepositoryRow, SignalRow, SourceRow, StackRow
from pulli.live.sources import GATES, Item, Source, Unreadable, gate_results, gate_source, safe
from pulli.names import new_id
from pulli.settings import Hearing
from pulli.shapes import Frozen
from pulli.store import RunRow, Store

MOST_REPOSITORIES = 50


class Full(Exception):
    pass


class NotYet(Exception):
    pass


class Repository(Frozen):
    id: str
    name: str
    secret: str
    added_at: datetime
    heard_at: datetime | None


def signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def told(event: str, body: bytes, repository: str) -> Item | None:
    said: Any = json.loads(body)
    if event != "issue_comment" or said["action"] not in {"created", "edited"}:
        return None
    if said["repository"]["full_name"].lower() != repository.lower() or "pull_request" not in said["issue"]:
        return None
    found = gate_results(json.dumps([said["comment"]]).encode(), repository)
    return found[0] if found else None


class Gates:
    def __init__(self, store: Store, token: str, hearing: Hearing) -> None:
        self.store, self.token = store, token
        self.hearing: Hearing = hearing

    async def listed(self, workspace: str | None = None) -> list[Repository]:
        query = select(RepositoryRow).order_by(RepositoryRow.added_at, RepositoryRow.id)
        if workspace:
            query = query.where(RepositoryRow.workspace == workspace)
        async with self.store.session() as session:
            rows = await session.scalars(query)
            return [Repository.model_validate(row, from_attributes=True) for row in rows]

    async def sources(self, workspace: str | None = None) -> list[Source]:
        return [gate_source(item.id, item.name, self.token) for item in await self.listed(workspace)]

    async def connect(self, seat: Seat, name: str) -> None:
        if self.hearing == "not yet":
            raise NotYet
        async with self.store.session.begin() as session:
            here = RepositoryRow.workspace == seat.workspace
            if (await session.scalar(select(func.count()).select_from(RepositoryRow).where(here)) or 0) >= (
                MOST_REPOSITORIES
            ):
                raise Full
            row = {"id": new_id(), "workspace": seat.workspace, "name": name, "secret": secrets.token_urlsafe(32)}
            added = await session.scalar(
                insert(RepositoryRow).values(row).on_conflict_do_nothing().returning(RepositoryRow.id)
            )
            if added:
                await session.execute(insert(SourceRow).values(name=f"gate:{added}", marks={}))
                note(session, seat, "repository.connected", name)

    async def disconnect(self, seat: Seat, repository: str) -> None:
        async with self.store.session.begin() as session:
            row = await session.get(RepositoryRow, repository)
            if row is None or row.workspace != seat.workspace:
                return
            named = func.lower(StackRow.repository) == row.name.lower()
            theirs = select(RunRow.id).where(RunRow.workspace == seat.workspace)
            await session.execute(
                update(StackRow).where(named, StackRow.run.in_(theirs)).values(repository=None, folder=None)
            )
            await session.execute(delete(SourceRow).where(SourceRow.name == f"gate:{row.id}"))
            note(session, seat, "repository.disconnected", row.name)
            await session.delete(row)

    async def hear(self, repository: str, event: str, body: bytes, signed: str) -> bool:
        if self.hearing != "is told":
            return False
        async with self.store.session() as session:
            row = await session.get(RepositoryRow, repository)
        secret = row.secret if row else secrets.token_urlsafe(32)
        if not hmac.compare_digest(signature(secret, body).encode(), signed.encode()) or row is None:
            return False
        try:
            item = told(event, body, row.name)
        except (Unreadable, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            item = None
        source = gate_source(row.id, row.name, "")
        async with self.store.session.begin() as session:
            await session.execute(update(RepositoryRow).where(RepositoryRow.id == row.id).values(heard_at=func.now()))
            await session.execute(
                update(SourceRow)
                .where(SourceRow.name == source.name)
                .values(trouble=None, failures=0, checked_at=func.now(), worked_at=func.now())
            )
            if item:
                await self._keep(session, source, item)
        return True

    async def _keep(self, session: Any, source: Source, item: Item) -> None:
        await session.execute(select(SourceRow.name).where(SourceRow.name == source.name).with_for_update())
        comment = item.key.split(" ")[0]
        mine = SignalRow.source == source.name
        before: Sequence[SignalRow] = list(await session.scalars(select(SignalRow).where(mine)))
        for row in before:
            if row.key.split(" ")[0] == comment:
                if row.published_at and item.published_at and row.published_at > item.published_at:
                    return
                await session.delete(row)
        await session.flush()
        session.add(
            SignalRow(
                source=source.name,
                key=item.key,
                title=item.title,
                link=safe(item.link, source.links, source.page),
                facts=item.about.model_dump(mode="json"),
                published_at=item.published_at,
            )
        )
        await session.flush()
        newest = select(SignalRow.id).where(mine).order_by(SignalRow.published_at.desc()).limit(GATES)
        await session.execute(delete(SignalRow).where(mine, SignalRow.id.not_in(newest)))
