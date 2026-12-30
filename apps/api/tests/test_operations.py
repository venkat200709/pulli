import asyncio
import re
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from psycopg.errors import LockNotAvailable
from sqlalchemy import delete, text, update
from sqlalchemy.exc import OperationalError

from pulli import migrate as migrations
from pulli.api.app import create_app
from pulli.migrate import migrate
from pulli.models.base import ModelUnavailable
from pulli.operations.probes import PARTS, STALE, Probes, now, standing
from pulli.operations.rows import BackupRow, ProbeRow
from pulli.settings import Settings
from pulli.store import Store
from tests.conftest import ROOT
from tests.fakes import FakeModel, FakeSandbox
from tests.test_store import URL

pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    migrate(URL)


@pytest.fixture
async def store() -> AsyncIterator[Store]:
    opened = Store(URL)
    async with opened.session.begin() as session:
        await session.execute(delete(ProbeRow))
        await session.execute(delete(BackupRow))
    yield opened
    await opened.close()


class NoModel(FakeModel):
    async def info(self) -> Any:
        raise ModelUnavailable("Ollama is not answering", "Start it.")


def probes(store: Store, model: Any = None) -> Probes:
    return Probes(store, model or FakeModel(), FakeSandbox(), "http://127.0.0.1:9", news=False, prices={"prompt": 0.1})


async def test_each_part_is_looked_at_and_its_days_are_counted(store: Store) -> None:
    async with store.session.begin() as session:
        session.add(BackupRow(at=now(), name="a.dump", bytes=1, seconds=1, rows=1))
    first = await probes(store).round()
    assert first["model"] and first["sandbox"] and first["news"] and first["backup"]
    assert not first["website"]
    second = await probes(store, NoModel()).round()
    assert not second["model"]
    found = {item.part: item for item in await standing(store)}
    assert tuple(found) == PARTS
    assert (found["model"].works, found["model"].days[0].held) == (False, 0.5)
    assert (found["sandbox"].works, found["sandbox"].days[0].held) == (True, 1)


async def test_an_old_backup_does_not_count(store: Store) -> None:
    assert not (await probes(store).round())["backup"]
    async with store.session.begin() as session:
        session.add(BackupRow(at=now() - timedelta(hours=31), name="a.dump", bytes=1, seconds=1, rows=1))
    assert not (await probes(store).round())["backup"]


async def test_a_silent_worker_is_named_and_the_rest_is_unknown(store: Store) -> None:
    assert {item.works for item in await standing(store)} == {None}
    await probes(store).round()
    async with store.session.begin() as session:
        await session.execute(update(ProbeRow).values(at=now() - STALE))
    found = {item.part: item.works for item in await standing(store)}
    assert found.pop("worker") is False
    assert set(found.values()) == {None}


async def _status(url: str) -> dict[str, bool | None]:
    app = create_app(Settings(database_url=url))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://localhost") as client:
        answer = await client.get("/api/status")
    assert answer.status_code == 200
    return {item["part"]: item["works"] for item in answer.json()["parts"]}


async def test_the_status_is_open_to_everybody(store: Store) -> None:
    await probes(store).round()
    found = await _status(URL)
    assert set(found) == {"database", *PARTS}
    assert (found["database"], found["model"], found["website"]) == (True, True, False)


async def test_the_status_answers_without_the_database() -> None:
    assert await _status("postgresql+psycopg://postgres:pulli@127.0.0.1:9/postgres") == {"database": False}


async def test_a_migration_does_not_queue_behind_a_long_read(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    tried: list[str] = []

    def busy(*_: object) -> None:
        tried.append("once")
        if len(tried) < 3:
            raise OperationalError("alter table", {}, LockNotAvailable())

    monkeypatch.setattr(migrations.command, "upgrade", busy)
    migrate(URL, pause=0)
    assert len(tried) == 3
    env = (ROOT / "apps/api/src/pulli/migrations/env.py").read_text()
    assert "set local lock_timeout = '5s'" in env
    async with store.engine.connect() as reader, store.engine.connect() as writer:
        await reader.execute(text("select count(*) from backups"))
        await writer.execute(text("set local lock_timeout = '100ms'"))
        with pytest.raises(OperationalError) as refused:
            await writer.execute(text("alter table backups add column note text"))
        assert isinstance(refused.value.orig, LockNotAvailable)
        await asyncio.gather(reader.rollback(), writer.rollback())


async def test_an_older_version_leaves_a_newer_database_alone(store: Store, capsys: pytest.CaptureFixture[str]) -> None:
    async with store.engine.begin() as connection:
        ours = await connection.scalar(text("select version_num from alembic_version"))
        await connection.execute(text("update alembic_version set version_num = '9999'"))
    try:
        await asyncio.to_thread(migrate, URL)
        assert "from a newer version" in capsys.readouterr().out
    finally:
        async with store.engine.begin() as connection:
            await connection.execute(text("update alembic_version set version_num = :ours"), {"ours": ours})


def test_a_new_version_only_adds_to_the_database() -> None:
    takes_away = re.compile(r"\b(drop_\w+|rename_table|alter_column)\b|\b(drop|rename|alter column)\b")
    for path in sorted((ROOT / "apps/api/src/pulli/migrations/versions").glob("*.py")):
        if path.stem >= "0005":
            upgrade = path.read_text().partition("def upgrade()")[2].partition("def downgrade()")[0]
            assert not takes_away.search(upgrade), path.name
