import asyncio
import json
import os

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from pulli import events as ev
from pulli.migrate import config, migrate
from pulli.store import PostgresJournal, Store

URL = os.environ.get("PULLI_TEST_DATABASE", "postgresql+psycopg://postgres:pulli@127.0.0.1:55432/postgres")
CREATED = ev.RunCreated(request="A bucket for app logs", benchmark="cis-aws-7.1.0")

pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    migrate(URL)


@pytest.fixture
async def store():
    opened = Store(URL)
    yield opened
    await opened.close()


async def test_events_come_back_in_order_with_their_types(store: Store) -> None:
    run = await store.create(CREATED)
    journal = PostgresJournal(store, run)
    await journal.append(ev.CodeStarted(round=0))
    await journal.append(ev.CodeDelta(round=0, text="resource"))
    events = await journal.events()
    assert [event.seq for event in events] == [1, 2, 3]
    assert events[0].payload == CREATED
    assert [event.seq for event in await store.events(run, after=2)] == [3]


async def test_many_writers_never_share_a_number(store: Store) -> None:
    run = await store.create(CREATED)
    await asyncio.gather(*(store.append(run, ev.CodeDelta(round=0, text=str(number))) for number in range(20)))
    assert [event.seq for event in await store.events(run)] == list(range(1, 22))


async def test_the_log_cannot_be_rewritten(store: Store) -> None:
    run = await store.create(CREATED)
    with pytest.raises(DatabaseError, match="append-only"):
        async with store.engine.begin() as connection:
            await connection.execute(text("update events set type = 'x' where log = :run"), {"run": run})


async def test_the_status_follows_the_log(store: Store) -> None:
    run = await store.create(CREATED)
    failed = ev.RunFailed(message="Ollama is not answering", next_step="Start it.")
    for payload, status in ((failed, "failed"), (ev.RunFinished(outcome="open"), "finished")):
        await store.append(run, payload)
        row = await store.run(run)
        assert row and row.status == status
    assert row.outcome == "open"


async def test_kept_files_are_found_by_their_digest_and_only_in_their_run(store: Store) -> None:
    run, other = await store.create(CREATED), await store.create(CREATED)
    digest = await store.keep(run, b"plan")
    assert await store.keep(run, b"plan") == digest
    assert await store.fetch(run, digest) == b"plan"
    assert await store.fetch(other, digest) is None


async def test_a_run_from_before_live_is_still_there_after_the_migration(store: Store) -> None:
    run = await store.create(CREATED)
    digest = await store.keep(run, b"plan")
    await asyncio.to_thread(command.downgrade, config(URL), "0003")
    async with store.engine.begin() as connection:
        older = "insert into events (run, seq, type, payload) values (:run, 2, 'code.started', :payload)"
        await connection.execute(text(older), {"run": run, "payload": ev.CodeStarted(round=0).model_dump_json()})
    await asyncio.to_thread(migrate, URL)
    assert [event.payload for event in await store.events(run)] == [CREATED, ev.CodeStarted(round=0)]
    assert await store.append(run, ev.CodeDelta(round=0, text="resource"))
    assert await store.fetch(run, digest) == b"plan"


async def test_an_older_version_reads_what_a_newer_one_wrote(store: Store) -> None:
    run = await store.create(CREATED)
    async with store.engine.begin() as connection:
        later = "insert into events (log, seq, type, payload) values (:run, :seq, :type, cast(:payload as jsonb))"
        for seq, kind in ((2, "code.started"), (3, "code.dreamt")):
            payload = json.dumps({"type": kind, "round": 0, "later": True})
            await connection.execute(text(later), {"run": run, "seq": seq, "type": kind, "payload": payload})
    assert [event.payload for event in await store.events(run)] == [CREATED, ev.CodeStarted(round=0)]


def test_the_migration_can_be_undone_and_redone() -> None:
    command.downgrade(config(URL), "base")
    migrate(URL)
    command.check(config(URL))
