import hashlib
import secrets
from datetime import datetime, timedelta
from typing import get_args

from sqlalchemy import ColumnElement, Row, Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pulli.accounts.audit import note
from pulli.accounts.github import Profile
from pulli.accounts.roles import HOME, Role, Seat
from pulli.accounts.rows import MemberRow, PersonRow, SessionRow, WorkspaceRow
from pulli.names import new_id
from pulli.shapes import Frozen
from pulli.store import Store

UNUSED, LONGEST = timedelta(days=7), timedelta(days=30)
TOUCHED = timedelta(minutes=5)
MOST_MEMBERS = 100


class NotInvited(Exception):
    pass


class NoOwner(Exception):
    pass


class LastOwner(Exception):
    pass


class NoSuchMember(Exception):
    pass


class TooMany(Exception):
    pass


class Member(Frozen):
    person: int
    login: str
    name: str | None
    role: Role
    added_at: datetime
    seen_at: datetime | None


class Workspace(Frozen):
    id: str
    name: str
    role: Role


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _seats() -> Select[int, str, str | None, str, str, str, bool]:
    return (
        select(
            PersonRow.id,
            PersonRow.login,
            PersonRow.name,
            MemberRow.workspace,
            WorkspaceRow.name,
            MemberRow.role,
            PersonRow.guest,
        )
        .join(MemberRow, MemberRow.person == PersonRow.id)
        .join(WorkspaceRow, WorkspaceRow.id == MemberRow.workspace)
    )


def _seat(row: Row[int, str, str | None, str, str, str, bool] | None) -> Seat | None:
    if row is None:
        return None
    named = dict(zip(("person", "login", "name", "workspace", "workspace_name", "role", "guest"), row, strict=True))
    return Seat.model_validate(named)


class Accounts:
    def __init__(self, store: Store) -> None:
        self.store = store

    async def local(self) -> int:
        async with self.store.session() as session:
            return await session.scalar(select(PersonRow.id).where(PersonRow.github.is_(None), ~PersonRow.guest)) or 0

    async def seat(self, person: int, workspace: str | None) -> Seat | None:
        query = _seats().where(PersonRow.id == person).order_by(MemberRow.added_at, MemberRow.workspace).limit(1)
        async with self.store.session() as session:
            if workspace:
                query = query.where(MemberRow.workspace == workspace)
            return _seat((await session.execute(query)).one_or_none())

    async def workspaces(self, person: int) -> list[Workspace]:
        query = (
            select(WorkspaceRow.id, WorkspaceRow.name, MemberRow.role)
            .join(MemberRow, MemberRow.workspace == WorkspaceRow.id)
            .where(MemberRow.person == person)
            .order_by(MemberRow.added_at, WorkspaceRow.id)
        )
        async with self.store.session() as session:
            return [Workspace.model_validate(row, from_attributes=True) for row in await session.execute(query)]

    async def sign_in(self, profile: Profile, owns_home: bool) -> str:
        token = secrets.token_urlsafe(32)
        async with self.store.session.begin() as session:
            person = await self._known(session, profile)
            if owns_home:
                await self._own_home(session, person, profile)
            if await session.scalar(select(MemberRow.person).where(MemberRow.person == person).limit(1)) is None:
                raise NotInvited if await self._has_owner(session) else NoOwner
            await session.execute(update(PersonRow).where(PersonRow.id == person).values(seen_at=func.now()))
            await session.execute(delete(SessionRow).where(SessionRow.person == person, self._over()))
            session.add(SessionRow(digest=digest(token), person=person))
        return token

    async def _has_owner(self, session: AsyncSession) -> bool:
        query = select(MemberRow.person).join(PersonRow, PersonRow.id == MemberRow.person)
        owners = query.where(MemberRow.workspace == HOME, MemberRow.role == "owner", PersonRow.github.is_not(None))
        return await session.scalar(owners.limit(1)) is not None

    async def _own_home(self, session: AsyncSession, person: int, profile: Profile) -> None:
        await self._locked(session, HOME)
        member = await session.get(MemberRow, (HOME, person))
        if member and member.role == "owner":
            return
        if member:
            member.role = "owner"
        else:
            session.add(MemberRow(workspace=HOME, person=person, role="owner"))
        await session.flush()
        home = await session.scalar(select(WorkspaceRow.name).where(WorkspaceRow.id == HOME)) or ""
        seat = Seat(
            person=person, login=profile.login, name=profile.name, workspace=HOME, workspace_name=home, role="owner"
        )
        note(session, seat, "member.role", profile.login, {"role": "owner", "because": "PULLI_OWNERS"})

    async def _known(self, session: AsyncSession, profile: Profile) -> int:
        named = {"login": profile.login, "name": profile.name}
        person = await session.scalar(
            insert(PersonRow)
            .values(github=profile.id, **named)
            .on_conflict_do_update(index_elements=["github"], set_=named)
            .returning(PersonRow.id)
        )
        assert person
        return person

    def _over(self) -> ColumnElement[bool]:
        return (SessionRow.used_at < func.now() - UNUSED) | (SessionRow.started_at < func.now() - LONGEST)

    async def session(self, token: str) -> tuple[int, str | None] | None:
        async with self.store.session.begin() as session:
            query = select(SessionRow.person, SessionRow.workspace, SessionRow.used_at < func.now() - TOUCHED)
            found = (
                await session.execute(query.where(SessionRow.digest == digest(token), ~self._over()))
            ).one_or_none()
            if found is None:
                return None
            person, workspace, stale = found
            if stale:
                await session.execute(
                    update(SessionRow).where(SessionRow.digest == digest(token)).values(used_at=func.now())
                )
            return person, workspace

    async def sign_out(self, token: str, everywhere: bool = False) -> None:
        async with self.store.session.begin() as session:
            mine = SessionRow.digest == digest(token)
            if everywhere:
                mine = SessionRow.person.in_(select(SessionRow.person).where(mine))
            await session.execute(delete(SessionRow).where(mine))

    async def turn_to(self, token: str, workspace: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(
                update(SessionRow).where(SessionRow.digest == digest(token)).values(workspace=workspace)
            )

    async def open(self, seat: Seat, name: str) -> str:
        workspace = new_id()
        async with self.store.session.begin() as session:
            session.add(WorkspaceRow(id=workspace, name=name))
            await session.flush()
            session.add(MemberRow(workspace=workspace, person=seat.person, role="owner"))
            note(session, seat.model_copy(update={"workspace": workspace}), "workspace.opened", name)
        return workspace

    async def rename(self, seat: Seat, name: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(update(WorkspaceRow).where(WorkspaceRow.id == seat.workspace).values(name=name))
            note(session, seat, "workspace.renamed", name, {"before": seat.workspace_name})

    async def settings_of(self, workspace: str) -> tuple[str | None, int | None]:
        async with self.store.session() as session:
            row = await session.get_one(WorkspaceRow, workspace)
            return row.webhook, row.keep_days

    async def members(self, workspace: str) -> list[Member]:
        query = (
            select(PersonRow, MemberRow)
            .join(MemberRow, MemberRow.person == PersonRow.id)
            .where(MemberRow.workspace == workspace)
            .order_by(MemberRow.added_at, PersonRow.id)
        )
        async with self.store.session() as session:
            return [
                Member(
                    person=person.id,
                    login=person.login,
                    name=person.name,
                    role=next(role for role in get_args(Role) if role == member.role),
                    added_at=member.added_at,
                    seen_at=person.seen_at,
                )
                for person, member in await session.execute(query)
                if person.github is not None
            ]

    async def add(self, seat: Seat, profile: Profile, role: Role) -> None:
        async with self.store.session.begin() as session:
            await self._locked(session, seat.workspace)
            here = select(func.count()).select_from(MemberRow).where(MemberRow.workspace == seat.workspace)
            if (await session.scalar(here) or 0) >= MOST_MEMBERS:
                raise TooMany
            person = await self._known(session, profile)
            fresh = insert(MemberRow).values(workspace=seat.workspace, person=person, role=role)
            added = await session.scalar(fresh.on_conflict_do_nothing().returning(MemberRow.person))
            if added:
                note(session, seat, "member.added", profile.login, {"role": role})

    async def _locked(self, session: AsyncSession, workspace: str) -> None:
        await session.execute(select(WorkspaceRow.id).where(WorkspaceRow.id == workspace).with_for_update())

    async def _member(self, session: AsyncSession, workspace: str, person: int) -> tuple[MemberRow, str]:
        await self._locked(session, workspace)
        login = await session.scalar(select(PersonRow.login).where(PersonRow.id == person))
        found = await session.get(MemberRow, (workspace, person))
        if found is None or login is None:
            raise NoSuchMember
        return found, login

    async def _keep_an_owner(self, session: AsyncSession, leaving: MemberRow) -> None:
        others = (
            select(MemberRow.person)
            .join(PersonRow, PersonRow.id == MemberRow.person)
            .where(
                MemberRow.workspace == leaving.workspace,
                MemberRow.role == "owner",
                MemberRow.person != leaving.person,
                PersonRow.seen_at.is_not(None),
            )
        )
        if leaving.role == "owner" and await session.scalar(others.limit(1)) is None:
            raise LastOwner

    async def change_role(self, seat: Seat, person: int, role: Role) -> None:
        async with self.store.session.begin() as session:
            member, login = await self._member(session, seat.workspace, person)
            if member.role == role:
                return
            await self._keep_an_owner(session, member)
            note(session, seat, "member.role", login, {"before": member.role, "role": role})
            member.role = role

    async def remove(self, seat: Seat, person: int) -> None:
        async with self.store.session.begin() as session:
            member, login = await self._member(session, seat.workspace, person)
            await self._keep_an_owner(session, member)
            note(session, seat, "member.removed", login, {"role": member.role})
            await session.delete(member)

    async def forget(self, person: int) -> None:
        async with self.store.session.begin() as session:
            seats = _seats().where(PersonRow.id == person).order_by(MemberRow.workspace)
            for seat in [_seat(row) for row in await session.execute(seats)]:
                assert seat
                member, login = await self._member(session, seat.workspace, person)
                try:
                    await self._keep_an_owner(session, member)
                except LastOwner as error:
                    raise LastOwner(seat.workspace_name) from error
                note(session, seat, "member.removed", login, {"role": member.role})
            await session.execute(delete(PersonRow).where(PersonRow.id == person))
