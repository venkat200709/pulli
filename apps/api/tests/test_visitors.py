import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import text

from pulli import events as ev
from pulli.accounts.guests import Guests
from pulli.accounts.roles import GUEST
from pulli.api.access import LACKS
from pulli.budget import Budget, Metered
from pulli.library import Library
from pulli.models.base import Finished, Prompt
from pulli.pipeline import Tools
from pulli.queue import RUNS
from pulli.recipe import recipe
from pulli.recorded import Shelf, record
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.retrieve import MADE_WITH, Index
from pulli.store import Store
from pulli.worker import register
from tests.conftest import ROOT
from tests.fakes import CLOSED, READING, FakeModel, FakeSandbox, fenced
from tests.office import Office, opened
from tests.test_api import schema
from tests.test_roles import ROUTES, Place
from tests.test_store import URL

__all__ = ["schema"]
pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]

LOGS = {"request": "A private bucket for app logs"}
PRICED = {"model_host": "openai", "price_prompt": 1.0, "price_answer": 2.0}


class Demo:
    def __init__(self, office: Office, tools: Tools) -> None:
        self.office, self.tools, self.given = office, tools, office.services

    async def work(self) -> None:
        self.tools.model.answers[:] = [json.dumps(READING), fenced(CLOSED)] * 4
        await self.given.jobs.run_worker_async(queues=[RUNS], wait=False, install_signal_handlers=False)


@pytest.fixture
def demo(library: Library, index: Index, kolam: Kolam) -> Any:
    @asynccontextmanager
    async def ready(**settings: Any) -> AsyncIterator[Demo]:
        async with opened(**{"guest_runs": 5, "guest_runs_each": 2, **settings}) as office:
            async with office.services.store.engine.begin() as connection:
                await connection.exec_driver_sql("truncate quotas, spending, procrastinate_jobs cascade")
                await connection.exec_driver_sql("delete from people where guest")
            made = recipe("a-model", {}, library.version, MADE_WITH)
            tools = Tools(FakeModel(), FakeSandbox(), library, index, kolam, "us-east-1", made)
            register(office.services.jobs, office.services.store, tools)
            yield Demo(office, tools)

    return ready


def of(address: str) -> dict[str, str]:
    return {"x-forwarded-for": address}


async def trial(client: httpx.AsyncClient, address: str) -> tuple[int, list[str]]:
    me = (await client.get("/api/me", headers=of(address))).json()
    return me["trial"]["left"], me["rights"]


async def test_a_visitor_starts_a_run_sees_it_and_nobody_else_does(demo: Any) -> None:
    async with demo() as here, here.office.browser() as one, here.office.browser() as other:
        assert await trial(one, "1.1.1.1") == (2, ["try"])
        assert (await one.get("/api/runs")).status_code == 401
        run = (await one.post("/api/runs", json=LOGS, headers=of("1.1.1.1"))).json()["id"]
        assert await trial(one, "1.1.1.1") == (1, ["read", "try"])
        assert (await one.get("/api/me")).json()["login"] is None
        await here.work()
        assert (await one.get(f"/api/runs/{run}/log")).json()[-1]["payload"]["outcome"] == "closed"
        assert (await one.get(f"/api/runs/{run}/evidence.zip")).status_code == 200
        assert (await other.get(f"/api/runs/{run}/log")).status_code == 401
        await other.post("/api/runs", json=LOGS, headers=of("2.2.2.2"))
        assert (await other.get(f"/api/runs/{run}/log")).status_code == 404
        assert [item["id"] for item in (await one.get("/api/runs")).json()["runs"]] == [run]


async def test_a_visitor_may_only_read_and_try(demo: Any) -> None:
    async with demo() as here, here.office.browser() as client:
        run = (await client.post("/api/runs", json=LOGS)).json()["id"]
        await here.work()
        place = Place(here.office, {"run": run, "kept": "report.json", "person": "1", "number": "0", "job": "1"})
        place.names |= {"stack": "aaaa-aaaa", "watch": "aaaa-aaaa", "exception": "aaaa-aaaa", "repository": "a"}
        for route, right in ROUTES:
            if right in GUEST:
                continue
            answer = await place.ask(client, route)
            hidden = answer.status_code == 404 and any(name in route for name in ("{stack}", "{watch}", "{exception}"))
            assert hidden or (answer.status_code == 403 and answer.json()["message"] == LACKS[right]), route


async def test_the_runs_of_a_day_are_used_up_for_one_and_for_all(demo: Any) -> None:
    async with demo() as here, here.office.browser() as client:

        async def start(address: str) -> int:
            client.cookies.clear()
            return (await client.post("/api/runs", json=LOGS, headers=of(address))).status_code

        assert [await start("1.1.1.1") for _ in range(3)] == [201, 201, 429]
        assert [await start(f"2001:db8::{tail}") for tail in range(3)] == [201, 201, 429]
        assert await trial(client, "3.3.3.3") == (1, ["try"])
        assert [await start("3.3.3.3") for _ in range(2)] == [201, 429]
        refused = await client.post("/api/runs", json=LOGS, headers=of("4.4.4.4"))
        assert "used up" in refused.json()["message"] and "recorded" in refused.json()["next_step"]
        assert await trial(client, "4.4.4.4") == (0, ["try"])


async def test_a_visitor_hears_where_a_hosted_model_is(demo: Any) -> None:
    hosted = PRICED | {"openai_url": "https://api.example.com/openai/v1", "day_dollars": 1.0}
    for settings, host in (({}, None), (hosted, "api.example.com")):
        async with demo(**settings) as here, here.office.browser() as client:
            assert (await client.get("/api/me")).json()["trial"]["model_at"] == host


async def test_a_repair_and_a_change_count_as_runs(demo: Any) -> None:
    async with demo() as here, here.office.browser() as client:
        run = (await client.post("/api/runs", json=LOGS)).json()["id"]
        await here.work()
        intent = (await client.get(f"/api/runs/{run}/report.json")).json()["intent"]
        changes = [await client.post(f"/api/runs/{run}/revise", json={"intent": intent}) for _ in range(2)]
        assert [answer.status_code for answer in changes] == [201, 429]


async def test_a_refused_request_costs_nothing(demo: Any) -> None:
    async with demo() as here, here.office.browser() as client:
        assert (await client.post("/api/runs", json={"request": "Hi"})).status_code == 422
        assert (await client.post("/api/runs", json={**LOGS, "benchmark": "v0"})).status_code == 422
        assert (await client.get("/api/me")).json()["trial"]["left"] == 2
        async with here.given.store.session() as session:
            assert await session.scalar(text("select count(*) from people where guest")) == 0


async def test_without_sign_in_a_public_demo_belongs_to_nobody(demo: Any) -> None:
    async with demo(github_client="", github_secret="") as here, here.office.browser() as client:
        me = (await client.get("/api/me")).json()
        assert (me["sign_in"], me["rights"], me["workspace"]) == (False, ["try"], None)
        assert (await client.get("/api/workspace")).status_code == 401
        assert (await client.get("/api/recorded")).status_code == 200


async def test_what_a_visitor_did_is_gone_after_a_day(demo: Any) -> None:
    async with demo() as here, here.office.browser() as old, here.office.browser() as young:
        gone = (await old.post("/api/runs", json=LOGS)).json()["id"]
        kept = (await young.post("/api/runs", json=LOGS)).json()["id"]
        await here.work()
        async with here.given.store.session.begin() as session:
            query = "update people set created_at = now() - :age where id = (select made_by from runs where id = :run)"
            await session.execute(text(query), {"age": timedelta(hours=25), "run": gone})
            await session.execute(text("update quotas set day = day - 1"))
        await here.given.keeping.tidy()
        assert (await old.get(f"/api/runs/{gone}/log")).status_code == 401
        assert (await young.get(f"/api/runs/{kept}/log")).status_code == 200
        async with here.given.store.session() as session:
            left = "select (select count(*) from people where guest), (select count(*) from quotas)"
            assert (await session.execute(text(left))).one() == (1, 0)
            assert await session.scalar(text("select count(*) from logs where id = :run"), {"run": gone}) == 0


def test_a_hosted_model_for_visitors_needs_a_cap() -> None:
    with pytest.raises(ValidationError, match="PULLI_DAY_DOLLARS, the most"):
        Settings(guest_runs=5, model_host="openai")
    with pytest.raises(ValidationError, match="PULLI_PRICE_PROMPT"):
        Settings(day_dollars=1)
    assert Settings(guest_runs=5, day_dollars=1, **PRICED).day_dollars == 1


async def spent(budget: Budget) -> float:
    async with budget.store.session() as session:
        return await session.scalar(text("select coalesce(sum(dollars), 0) from spending")) or 0.0


@pytest.fixture
async def purse() -> AsyncIterator[Any]:
    store = Store(URL)
    async with store.session.begin() as session:
        await session.execute(text("truncate spending"))
    yield lambda most: Budget(store, Settings(day_dollars=most, **PRICED))
    await store.close()


async def test_the_model_stops_before_a_day_costs_more_than_allowed(purse: Any) -> None:
    budget = purse(0.02)
    model = FakeModel(*["word " * 40] * 9)
    metered = Metered(model, budget)
    prompt = Prompt(name="generate", version="1", system="s", user="u" * 2000)
    written = [piece async for piece in metered.stream(prompt)]
    assert isinstance(written[-1], Finished)
    assert await spent(budget) == pytest.approx(3e-6)
    await budget.reserve(0.015)
    with pytest.raises(Exception, match="may cost in one day") as stopped:
        _ = [piece async for piece in metered.stream(prompt)]
    assert "tomorrow" in stopped.value.next_step
    assert len(model.prompts) == 1 and await spent(budget) <= 0.02


async def test_questions_at_once_cannot_pass_the_limit(purse: Any) -> None:
    budget = purse(0.0101)
    given = await asyncio.gather(*(budget.reserve(0.002) for _ in range(20)))
    assert sum(day is not None for day in given) == 5
    assert await spent(budget) == pytest.approx(0.01)


async def test_a_call_that_breaks_counts_in_full(purse: Any) -> None:
    budget = purse(1)
    metered = Metered(FakeModel(RuntimeError("gone")), budget)
    with pytest.raises(RuntimeError):
        _ = [piece async for piece in metered.stream(Prompt(name="a", version="1", system="", user=""))]
    assert await spent(budget) > 0.006


async def test_nobody_starts_a_run_that_the_day_cannot_pay(demo: Any) -> None:
    async with demo(day_dollars=0.2, **PRICED) as here, here.office.browser() as client:
        assert (await client.get("/api/me")).json()["trial"]["left"] == 2
        await here.given.budget.reserve(0.15)
        assert (await client.get("/api/me")).json()["trial"]["left"] == 0
        assert (await client.post("/api/runs", json=LOGS)).status_code == 429


async def test_two_at_once_cannot_take_the_last_run() -> None:
    store = Store(URL)
    async with store.session.begin() as session:
        await session.execute(text("truncate quotas"))
    guests = Guests(store, 3, 10)
    taken = await asyncio.gather(*(guests.take(f"10.0.0.{turn}") for turn in range(8)))
    await store.close()
    assert sum(taken) == 3


async def test_a_run_is_recorded_and_read_without_the_database(demo: Any, tmp_path: Any) -> None:
    async with demo() as here, here.office.browser() as client:
        run = (await client.post("/api/runs", json=LOGS)).json()["id"]
        await here.work()
        store = here.given.store
        assert await record(tmp_path, store, run) == 3
        (tmp_path / "runs.yaml").write_text(json.dumps([{"id": run, "shows": "A line that closes at once"}]))
        shelf = Shelf(tmp_path)
        assert await shelf.events(run) == await store.events(run)
        proof = next(e.payload for e in await store.events(run) if isinstance(e.payload, ev.ProofBuilt))
        assert await shelf.fetch(run, proof.bundle) == await store.fetch(run, proof.bundle)
        assert await shelf.fetch(run, "0" * 64) is None and await shelf.events("aaaa-aaaa") == []
        here.given.shelf = shelf
        async with here.office.browser() as stranger:
            listed = (await stranger.get("/api/recorded")).json()
            assert [(item["id"], item["outcome"], item["states"]) for item in listed] == [
                (run, "closed", ["holds"] * len(listed[0]["states"]))
            ]
            for path in ("log", "map/0", "report.json", "report.pdf", "evidence.zip", "report.sarif"):
                assert (await stranger.get(f"/api/recorded/{run}/{path}")).status_code == 200, path
            assert (await stranger.get(f"/api/recorded/{run}/stream")).text.endswith("event: end\ndata: {}\n\n")
            assert (await stranger.get("/api/recorded/aaaa-aaaa/log")).status_code == 404
            assert (await stranger.get(f"/api/runs/{run}/log")).status_code == 401


async def test_the_runs_that_come_with_pulli_can_be_opened() -> None:
    shelf = Shelf(ROOT / "demo")
    folders = {path.name for path in (ROOT / "demo").iterdir() if path.is_dir()}
    assert folders == {item.id for item in shelf.runs}
    for item in shelf.runs:
        kept = {path.name.removesuffix(".gz") for path in (ROOT / "demo" / item.id).glob("*.gz")}
        assert item.seconds > 0 and item.state.recipe and item.state.recipe.model != "fake"
        for digest in kept:
            assert await shelf.fetch(item.id, digest)
