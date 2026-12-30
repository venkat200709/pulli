import hashlib
import ipaddress
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pulli.accounts.people import digest
from pulli.accounts.rows import MemberRow, PersonRow, QuotaRow, SessionRow, WorkspaceRow
from pulli.budget import today
from pulli.names import new_id
from pulli.store import Store

EVERYBODY = "everybody"
KEPT = timedelta(days=1)


def _network(address: str) -> str:
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return address
    return str(ipaddress.ip_network((found, 64), strict=False)) if found.version == 6 else address


class Guests:
    def __init__(self, store: Store, together: int, each: int) -> None:
        self.store, self.together, self.each = store, together, each
        self._salt = secrets.token_bytes(16)

    @property
    def welcome(self) -> bool:
        return self.together > 0

    def _name(self, address: str) -> str:
        return hashlib.sha256(self._salt + _network(address).encode()).hexdigest()[:32]

    async def _add(self, session: AsyncSession, who: str, most: int) -> bool:
        row = insert(QuotaRow).values(day=today(), who=who, used=1)
        added = row.on_conflict_do_update(
            index_elements=["day", "who"], set_={"used": QuotaRow.used + 1}, where=QuotaRow.used < most
        )
        return await session.scalar(added.returning(QuotaRow.used)) is not None

    async def take(self, address: str) -> bool:
        async with self.store.session() as session:
            taken = await self._add(session, self._name(address), self.each) and await self._add(
                session, EVERYBODY, self.together
            )
            await (session.commit() if taken else session.rollback())
            return taken

    async def left(self, address: str) -> int:
        name = self._name(address)
        async with self.store.session() as session:
            rows = await session.execute(
                select(QuotaRow.who, QuotaRow.used).where(QuotaRow.day == today(), QuotaRow.who.in_([name, EVERYBODY]))
            )
            used = {row.who: row.used for row in rows}
        return max(0, min(self.each - used.get(name, 0), self.together - used.get(EVERYBODY, 0)))

    async def let_in(self) -> tuple[int, str]:
        token, workspace = secrets.token_urlsafe(32), new_id()
        async with self.store.session.begin() as session:
            person = PersonRow(login="visitor", guest=True)
            session.add_all([person, WorkspaceRow(id=workspace, name="Your runs")])
            await session.flush()
            session.add(MemberRow(workspace=workspace, person=person.id, role="engineer"))
            session.add(SessionRow(digest=digest(token), person=person.id))
            await session.execute(update(PersonRow).where(PersonRow.id == person.id).values(seen_at=func.now()))
            return person.id, token


async def forget_quotas(session: AsyncSession) -> None:
    await session.execute(delete(QuotaRow).where(QuotaRow.day < today()))
