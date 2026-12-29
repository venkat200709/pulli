import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from pulli import events as ev
from pulli.api.app import create_app
from pulli.api.guard import Limit
from pulli.library import Library
from pulli.migrate import migrate
from pulli.models.base import ModelUnavailable
from pulli.pipeline import Tools
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.retrieve import Index
from pulli.worker import register
from tests.fakes import CLOSED, READING, FakeModel, FakeSandbox, fenced
from tests.test_store import URL

pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]
PUBLIC = json.dumps({**READING, "readers": "everyone"})


class Site:
    def __init__(self, app: Any, client: httpx.AsyncClient, given: Tools) -> None:
        self.app, self.client, self.tools = app, client, given
        self.services = app.state.services

    def answers(self, *answers: str | Exception) -> None:
        self.tools.model.answers[:] = answers

    async def start(self, text: str = "A private bucket for app logs") -> str:
        response = await self.client.post("/api/runs", json={"request": text})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def work(self) -> None:
        await self.services.jobs.run_worker_async(queues=["runs"], wait=False, install_signal_handlers=False)

    async def log(self, run: str) -> list[dict[str, Any]]:
        return (await self.client.get(f"/api/runs/{run}/log")).json()


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    migrate(URL)


@pytest.fixture
async def site(library: Library, index: Index, kolam: Kolam) -> AsyncIterator[Site]:
    app = create_app(Settings(database_url=URL, runs_per_minute=1000))
    given = Tools(FakeModel(), FakeSandbox(), library, index, kolam, "us-east-1")
    services = app.state.services
    services.model = given.model
    register(services.jobs, services.store, given)
    transport = httpx.ASGITransport(app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://pulli.test") as client,
    ):
        async with services.store.engine.begin() as connection:
            await connection.exec_driver_sql("truncate procrastinate_jobs cascade")
        yield Site(app, client, given)


async def test_a_request_becomes_a_closed_line_with_evidence(site: Site) -> None:
    site.answers(json.dumps(READING), fenced(CLOSED))
    run = await site.start()
    assert (await site.client.get(f"/api/runs/{run}/evidence.zip")).status_code == 409
    await site.work()
    log = await site.log(run)
    assert log[-1]["payload"] == {"type": "run.finished", "outcome": "closed"}
    told = await site.client.get(f"/api/runs/{run}/report.json")
    assert told.json()["outcome"] == "closed"
    zipped = await site.client.get(f"/api/runs/{run}/evidence.zip")
    assert zipped.content[:2] == b"PK"
    assert zipped.headers["content-disposition"] == f'attachment; filename="pulli-{run}.zip"'


async def test_the_stream_replays_then_resumes_from_the_last_event(site: Site) -> None:
    site.answers(json.dumps(READING), fenced(CLOSED))
    run = await site.start()
    await site.work()
    log = await site.log(run)

    async def seen(**given: Any) -> list[int]:
        text = (await site.client.get(f"/api/runs/{run}/stream", **given)).text
        assert text.endswith("event: end\ndata: {}\n\n")
        return [int(line[4:]) for line in text.splitlines() if line.startswith("id: ")]

    last = log[-1]["seq"]
    assert await seen() == list(range(1, last + 1))
    assert await seen(headers={"Last-Event-ID": str(last - 2)}) == [last - 1, last]
    assert await seen(params={"after": last - 1}) == [last]


async def test_the_stream_delivers_new_events_at_once(site: Site) -> None:
    run = await site.start()
    hub, store = site.services.hub, site.services.store
    following = hub.follow(store, run, 1)
    waiting = asyncio.create_task(anext(following))
    await asyncio.sleep(0.2)
    began = asyncio.get_running_loop().time()
    await store.append(run, ev.CodeStarted(round=0))
    event = await asyncio.wait_for(waiting, 2)
    assert event.seq == 2
    assert asyncio.get_running_loop().time() - began < 0.3
    await following.aclose()


async def test_a_question_waits_and_its_answer_continues_the_run(site: Site) -> None:
    site.answers(PUBLIC, fenced(CLOSED))
    run = await site.start("Photos that anyone can open")
    await site.work()
    assert (await site.log(run))[-2]["payload"]["type"] == "intent.asked"
    wrong = await site.client.post(f"/api/runs/{run}/answer", json={"question": "exposure", "choice": "maybe"})
    assert wrong.status_code == 422
    said = {"question": "exposure", "choice": "private"}
    answers = await asyncio.gather(*(site.client.post(f"/api/runs/{run}/answer", json=said) for _ in range(2)))
    assert sorted(item.status_code for item in answers) == [202, 409]
    await site.work()
    assert (await site.log(run))[-1]["payload"]["outcome"] == "closed"


async def test_changing_an_assumption_starts_a_new_run_from_that_stage(site: Site) -> None:
    site.answers(json.dumps(READING), fenced(CLOSED), fenced(CLOSED))
    run = await site.start()
    await site.work()
    read = next(item["payload"]["intent"] for item in await site.log(run) if item["payload"]["type"] == "intent.read")
    changed = {**read, "region": "ap-south-1"}
    response = await site.client.post(f"/api/runs/{run}/revise", json={"intent": changed})
    child = response.json()["id"]
    await site.work()
    log = await site.log(child)
    assert (log[0]["payload"]["parent"], log[-1]["payload"]["outcome"]) == (run, "closed")
    assert "understand" not in {item["payload"].get("stage") for item in log}
    renamed = {**read, "resources": [{**read["resources"][0], "name": "other"}]}
    assert (await site.client.post(f"/api/runs/{run}/revise", json={"intent": renamed})).status_code == 409


async def test_a_run_that_stopped_can_continue(site: Site) -> None:
    site.answers(ModelUnavailable("Ollama is not answering"))
    run = await site.start()
    await site.work()
    assert (await site.log(run))[-1]["payload"]["type"] == "run.failed"
    site.answers(json.dumps(READING), fenced(CLOSED))
    assert (await site.client.post(f"/api/runs/{run}/continue")).status_code == 202
    await site.work()
    assert (await site.log(run))[-1]["payload"]["outcome"] == "closed"
    assert (await site.client.post(f"/api/runs/{run}/continue")).status_code == 409


async def test_a_crash_is_retried_and_then_told_plainly(site: Site) -> None:
    site.answers(*[RuntimeError("bug")] * 9)
    run = await site.start()
    for _ in range(4):
        async with site.services.store.engine.begin() as connection:
            await connection.exec_driver_sql("update procrastinate_jobs set scheduled_at = null where status = 'todo'")
        await site.work()
    kinds = [item["payload"]["type"] for item in await site.log(run)]
    assert kinds.count("run.failed") == 1
    assert (await site.log(run))[-1]["payload"]["message"] == "Something went wrong inside Pulli"


@pytest.mark.parametrize(
    ("given", "status"),
    [
        ({"json": {"request": "short"}}, 422),
        ({"json": {"request": "x" * 1001}}, 422),
        ({"json": {"request": "A private bucket", "benchmark": "cis-aws-9"}}, 422),
        ({"content": b"request=a private bucket", "headers": {"content-type": "text/plain"}}, 415),
        ({"json": {"request": "x" * 70_000}}, 413),
        ({"json": {"request": "A private bucket"}, "headers": {"origin": "https://evil.example"}}, 403),
        ({"json": {"request": "A private bucket"}, "headers": {"sec-fetch-site": "cross-site"}}, 403),
    ],
)
async def test_bad_requests_are_refused_with_a_next_step(site: Site, given: dict[str, Any], status: int) -> None:
    response = await site.client.post("/api/runs", **given)
    assert response.status_code == status
    assert response.json()["message"] and response.json()["next_step"]


async def test_unknown_runs_are_not_found(site: Site) -> None:
    for path in ("log", "stream", "report.json"):
        assert (await site.client.get(f"/api/runs/aaaa-bbbb/{path}")).status_code == 404
    assert (await site.client.get("/api/runs/..%2Fetc/log")).status_code in {404, 422}


async def test_every_answer_carries_the_security_headers(site: Site) -> None:
    headers = (await site.client.get("/api/live")).headers
    assert headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in headers["content-security-policy"]


async def test_health_says_what_is_wrong(site: Site) -> None:
    good = (await site.client.get("/api/health")).json()
    assert (good["database"], good["model"], good["message"]) == (True, True, None)

    class Down(FakeModel):
        async def info(self) -> Any:
            raise ModelUnavailable("Ollama is not answering")

    site.services.model = Down()
    bad = (await site.client.get("/api/health")).json()
    assert (bad["model"], bad["message"]) == (False, "Ollama is not answering")


def test_the_limit_refills_over_time() -> None:
    limit = Limit(2)
    assert [limit.allows("a", 0), limit.allows("a", 0), limit.allows("a", 0)] == [True, True, False]
    assert limit.allows("b", 0)
    assert limit.allows("a", 30)
    assert not limit.allows("a", 30)
