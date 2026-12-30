import asyncio
import json
import os
import signal
from contextlib import suppress
from datetime import timedelta
from typing import Any

import pytest
from procrastinate.exceptions import AlreadyEnqueued
from sqlalchemy import cast, delete, func, update
from sqlalchemy.dialects.postgresql import JSONB

from pulli.accounts.rows import WorkspaceRow
from pulli.live.events import StackChecking
from pulli.live.outward import NotDelivered
from pulli.live.rows import SignalRow, SourceRow, StackRow, WatchRow
from pulli.live.work import Live
from pulli.live.work import register as register_live
from pulli.queue import NOTICES, STACKS, UPKEEP, WATCHES
from pulli.store import RunRow
from pulli.worker import serve
from tests.fakes import CLOSED, READING, block, fenced
from tests.rooms import FakeRoom
from tests.test_api import Site, schema, site, submit
from tests.test_stacks import Changing

__all__ = ["schema", "site"]
pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]
SEEN = {"stack.saved", "stack.checked"}


class Hook:
    def __init__(self) -> None:
        self.status, self.bodies = 200, []

    async def __call__(self, url: str, body: dict[str, object], inside: bool) -> None:
        self.bodies.append(body)
        if self.status != 200:
            raise NotDelivered(f"{url} answered with status {self.status}")


class Desk:
    def __init__(self, site: Site) -> None:
        self.site, self.sandbox, self.room, self.hook = site, Changing(), FakeRoom(), Hook()
        given = site.services
        self.live = Live(
            stacks=given.stacks,
            watches=given.watches,
            sandbox=self.sandbox,
            room=self.room,
            model=given.model,
            news=None,
            exceptions=given.exceptions,
            keeping=given.keeping,
            inside=False,
            site="http://localhost:3000",
            look_seconds=0.05,
        )
        register_live(given.jobs, self.live)

    async def work(self, *queues: str) -> None:
        await self.site.services.jobs.run_worker_async(queues=list(queues), wait=False, install_signal_handlers=False)

    async def finished(self) -> str:
        self.site.answers(json.dumps(READING), fenced(CLOSED))
        run = await self.site.start()
        await self.site.work()
        return run

    async def saved(self) -> str:
        return (await self.site.client.post(f"/api/runs/{await self.finished()}/stack")).json()["stack"]

    async def get(self, path: str) -> Any:
        return (await self.site.client.get(path)).json()

    async def tick(self) -> None:
        with suppress(AlreadyEnqueued):
            await self.site.services.jobs.configure_task("pulli.catch_up").defer_async(timestamp=0)
        await self.work(UPKEEP)

    async def change(self, statement: Any) -> None:
        async with self.site.services.store.session.begin() as session:
            await session.execute(statement)


@pytest.fixture
async def desk(site: Site, monkeypatch: pytest.MonkeyPatch) -> Desk:
    monkeypatch.setattr("pulli.live.tending.POLL_SECONDS", 0.02)
    found = Desk(site)
    monkeypatch.setattr("pulli.live.work.send", found.hook)
    await found.change(update(StackRow).values(removed_at=func.now()))
    await found.change(update(WorkspaceRow).values(webhook="https://hooks.example.test/secret-path"))
    await found.change(update(RunRow).where(RunRow.status == "running").values(status="failed"))
    await found.change(update(WatchRow).values(ended_at=func.now()))
    return found


async def test_a_finished_run_is_kept_and_listed(desk: Desk) -> None:
    run = await desk.finished()
    client = desk.site.client
    assert await desk.get(f"/api/runs/{run}/stack") == {"stack": None}
    stack = (await client.post(f"/api/runs/{run}/stack")).json()["stack"]
    assert await desk.get(f"/api/runs/{run}/stack") == {"stack": stack}
    view = await desk.get("/api/stacks")
    assert [item["id"] for item in view["stacks"]] == [stack]
    shown = view["stacks"][0]
    assert (shown["states"], shown["closed"], shown["last"]["type"]) == (["holds"] * 4, True, "stack.checked")
    assert "checks" not in shown["tools"]
    assert {item["name"] for item in view["sources"]} >= {"aws-bulletins", "checkov", "aws-provider"}
    one = await desk.get(f"/api/stacks/{stack}")
    assert {event["payload"]["type"] for event in one["log"]} == SEEN
    assert (one["buckets"], one["emulator"], one["untried"]) == (["aws_s3_bucket.logs"], "AWS Emulator", [])


@pytest.mark.parametrize("broken", [{"valid": False}, {"missing": 1}, {"states": ["holds", "open"]}])
async def test_an_open_stack_comes_first(desk: Desk, broken: dict[str, Any]) -> None:
    older, newer = await desk.saved(), await desk.saved()
    listed = [item["id"] for item in (await desk.get("/api/stacks"))["stacks"]]
    assert listed == [newer, older]
    standing = StackRow.standing.op("||")(cast(broken, JSONB))
    await desk.change(update(StackRow).where(StackRow.id == older).values(standing=standing))
    stacks = (await desk.get("/api/stacks"))["stacks"]
    assert [(item["id"], item["closed"]) for item in stacks] == [(older, False), (newer, True)]


async def test_a_run_without_a_result_cannot_be_kept(desk: Desk) -> None:
    run = await desk.site.start()
    refused = await desk.site.client.post(f"/api/runs/{run}/stack")
    assert (refused.status_code, "finished run" in refused.json()["message"]) == (409, True)
    assert (await desk.site.client.post("/api/runs/zzzz-zzzz/stack")).status_code == 404


async def test_a_new_version_checks_every_saved_stack_and_tells_somebody(desk: Desk) -> None:
    stack = await desk.saved()
    await desk.tick()
    await desk.work(STACKS, NOTICES)
    assert not desk.hook.bodies
    desk.sandbox.found, desk.sandbox.stricter = {**desk.sandbox.found, "checkov": "newer"}, True
    await desk.tick()
    await desk.work(STACKS, NOTICES)
    said = desk.hook.bodies[0]
    assert said["link"] == f"http://localhost:3000/live/{stack}"
    assert "Checkov went from test to newer" in str(said["text"])
    log = (await desk.get(f"/api/stacks/{stack}"))["log"]
    assert log[-1]["payload"] == {"type": "stack.notified", "host": "hooks.example.test", "sent": True}
    assert (await desk.get("/api/stacks"))["stacks"][0]["states"].count("open") == 1
    await desk.tick()
    await desk.work(STACKS, NOTICES)
    assert len(desk.hook.bodies) == 1


async def test_a_stack_that_opened_can_be_closed_in_a_new_run(desk: Desk) -> None:
    stack, client = await desk.saved(), desk.site.client
    assert (await client.post(f"/api/stacks/{stack}/repair")).status_code == 409
    desk.sandbox.found, desk.sandbox.stricter = {**desk.sandbox.found, "checkov": "newer"}, True
    await desk.tick()
    await desk.work(STACKS)
    run = (await client.post(f"/api/stacks/{stack}/repair")).json()["id"]
    first = (await desk.site.log(run))[0]["payload"]
    assert first["parent"] == (await desk.get(f"/api/stacks/{stack}"))["stack"]["run"]
    assert first["given"]["repair"] and first["given"]["code"].count("resource") == 4


async def test_somebody_can_ask_for_a_check(desk: Desk) -> None:
    stack = await desk.saved()
    assert (await desk.site.client.post(f"/api/stacks/{stack}/check")).status_code == 202
    await desk.work(STACKS)
    last = (await desk.get(f"/api/stacks/{stack}"))["log"][-1]["payload"]
    assert (last["type"], last["because"]) == ("stack.checked", ["Somebody asked for it"])


async def test_a_check_that_was_cut_off_starts_again(desk: Desk) -> None:
    stack = await desk.saved()

    await desk.live.stacks.add(stack, StackChecking(because=("Somebody asked for it",)))
    await desk.tick()
    await desk.work(STACKS)
    assert (await desk.get(f"/api/stacks/{stack}"))["stack"]["last"]["type"] == "stack.checked"


async def test_a_watch_streams_its_looks_until_it_is_stopped(desk: Desk) -> None:

    stack, client = await desk.saved(), desk.site.client
    watch = (await client.post(f"/api/stacks/{stack}/watch")).json()["watch"]
    assert (await client.post(f"/api/stacks/{stack}/watch")).json()["watch"] == watch
    work = asyncio.create_task(desk.work(WATCHES))

    async def until(kind: str) -> dict[str, Any]:
        async with asyncio.timeout(10):
            while True:
                for event in await desk.get(f"/api/watches/{watch}/log"):
                    if event["payload"]["type"] == kind:
                        return event["payload"]
                await asyncio.sleep(0.02)

    async def ask(wish: str, resource: str | None = None) -> int:
        body = {"wish": wish, "resource": resource}
        return (await client.post(f"/api/watches/{watch}/wish", json=body)).status_code

    await until("watch.deployed")
    assert (await desk.get("/api/stacks"))["stacks"][0]["watch"] == watch
    assert await ask("make_public", "aws_s3_bucket.other") == 409
    assert await ask("make_public", "aws_s3_bucket.logs") == 202
    assert (await until("watch.changed"))["opened"] == ["s3-no-public-principal@aws_s3_bucket.logs"]
    assert await ask("stop") == 202
    await work
    assert await ask("put_back") == 409
    text = (await client.get(f"/api/watches/{watch}/stream")).text
    assert "watch.changed" in text and text.endswith("event: end\ndata: {}\n\n")
    assert (await desk.get("/api/stacks"))["stacks"][0]["watch"] is None


async def test_a_second_watch_waits_for_the_first(desk: Desk) -> None:
    first, second = await desk.saved(), await desk.saved()
    client = desk.site.client
    assert (await client.post(f"/api/stacks/{first}/watch")).status_code == 201
    refused = await client.post(f"/api/stacks/{second}/watch")
    assert (refused.status_code, "4 GB" in refused.json()["message"]) == (409, True)


async def test_a_lost_watch_is_picked_up_again(desk: Desk) -> None:
    stack = await desk.saved()
    watch = await desk.live.watches.start(stack, 1)
    await desk.tick()
    jobs = await desk.site.services.jobs.job_manager.list_jobs_async(queue=WATCHES)
    assert not [job for job in jobs if job.lock == watch]
    await desk.change(update(WatchRow).values(started_at=func.now() - timedelta(minutes=1)))
    await desk.tick()
    jobs = await desk.site.services.jobs.job_manager.list_jobs_async(queue=WATCHES)
    assert [job.status for job in jobs if job.lock == watch] == ["todo"]


async def test_a_removed_stack_is_gone(desk: Desk) -> None:
    stack, client = await desk.saved(), desk.site.client
    assert (await client.request("DELETE", f"/api/stacks/{stack}", json={})).json() == {"stack": None}
    assert (await client.get(f"/api/stacks/{stack}")).status_code == 404
    assert (await client.post(f"/api/stacks/{stack}/check")).status_code == 404
    assert (await desk.get("/api/stacks"))["stacks"] == []


async def test_a_signal_names_the_stacks_it_touches_and_only_those(desk: Desk) -> None:
    stack = await desk.saved()
    await desk.change(delete(SignalRow))
    await desk.get("/api/stacks")
    for number, kinds in enumerate((["aws_s3_bucket"], ["aws_efs_file_system"])):
        name = "Amazon S3" if number == 0 else "Amazon EFS"
        row = SignalRow(
            source="aws-bulletins",
            key=str(number),
            title=name,
            link="https://aws.amazon.com/",
            facts={"services": [name], "kinds": kinds},
        )
        async with desk.site.services.store.session.begin() as session:
            session.add(row)
    await desk.change(update(SourceRow).values(trouble="It did not answer"))
    view = await desk.get("/api/stacks")
    assert {item["title"]: item["touches"] for item in view["signals"]} == {
        "Amazon S3": [{"stack": stack, "why": "It uses Amazon S3"}],
        "Amazon EFS": [],
    }
    assert not view["signals"][0]["published"]
    assert view["sources"][0]["trouble"] == "It did not answer"
    await desk.change(delete(SignalRow))


async def test_code_that_was_only_checked_can_be_kept_open(desk: Desk) -> None:
    run = (await submit(desk.site, block(""), repair=False)).json()["id"]
    await desk.site.work()
    stack = (await desk.site.client.post(f"/api/runs/{run}/stack")).json()["stack"]
    shown = (await desk.get("/api/stacks"))["stacks"][0]
    assert (shown["id"], shown["closed"]) == (stack, False)


async def test_one_process_serves_every_queue_and_stops_when_asked(desk: Desk) -> None:
    stack = await desk.saved()
    work = asyncio.create_task(serve(desk.site.services.jobs, desk.site.services.settings))
    async with asyncio.timeout(20):
        await desk.site.client.post(f"/api/stacks/{stack}/check")
        while (await desk.get(f"/api/stacks/{stack}"))["log"][-1]["seq"] < 4:
            await asyncio.sleep(0.1)
        await desk.site.client.post(f"/api/stacks/{stack}/watch")
        while not desk.room.told:
            await asyncio.sleep(0.1)
        os.kill(os.getpid(), signal.SIGTERM)
        await work
