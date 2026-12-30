import io
import json
import zipfile
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from pulli.accounts.roles import HOME
from pulli.accounts.rows import AuditRow, PersonRow, WorkspaceRow
from pulli.gate.comment import MARK
from pulli.library import Library
from pulli.live.exceptions import today
from pulli.live.gates import signature
from pulli.live.outward import NotAllowed, NotDelivered, readable, send
from pulli.live.rows import ExceptionRow
from pulli.live.work import Live
from pulli.live.work import register as register_live
from pulli.pipeline import Tools
from pulli.queue import NOTICES, RUNS, UPKEEP
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.retrieve import Index
from pulli.store import RunRow
from pulli.worker import register
from tests.fakes import CLOSED, READING, FakeModel, block, fenced
from tests.office import Office, opened
from tests.rooms import FakeRoom
from tests.test_api import schema
from tests.test_stacks import Changing

__all__ = ["schema"]
pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]
KEPT = ("logs", "runs", "stacks", "watches", "events", "blobs", "shares", "exceptions", "feedback", "repositories")


class Team:
    def __init__(self, office: Office, model: FakeModel) -> None:
        self.office, self.model, self.told = office, model, list[tuple[str, dict[str, Any]]]()
        self.services = office.services

    async def work(self, *queues: str) -> None:
        await self.services.jobs.run_worker_async(queues=list(queues), wait=False, install_signal_handlers=False)

    async def closed(self, client: httpx.AsyncClient) -> str:
        self.model.answers[:] = [json.dumps(READING), fenced(CLOSED)]
        run = (await client.post("/api/runs", json={"request": "A private bucket for app logs"})).json()["id"]
        await self.work(RUNS)
        return run

    async def open(self, client: httpx.AsyncClient) -> tuple[str, str]:
        sent = {"files": [{"name": "main.tf", "text": block("")}], "repair": False}
        run = (await client.post("/api/runs/check", json=sent)).json()["id"]
        await self.work(RUNS)
        stack = (await client.post(f"/api/runs/{run}/stack", json={})).json()["stack"]
        shown = (await client.get(f"/api/stacks/{stack}")).json()
        dots = shown["log"][-1]["payload"]["judged"]["dots"]
        return stack, next(item["dot"] for item in dots if item["state"] == "open")

    async def tick(self, task: str = "pulli.catch_up") -> None:
        async with self.services.store.engine.begin() as connection:
            await connection.exec_driver_sql("delete from procrastinate_jobs")
        await self.services.jobs.configure_task(task).defer_async(timestamp=0)
        await self.work(UPKEEP)
        await self.work(NOTICES)

    async def count(self, table: str) -> int:
        async with self.services.store.session() as session:
            return await session.scalar(text(f"select count(*) from {table}")) or 0

    async def change(self, statement: Any) -> None:
        async with self.services.store.session.begin() as session:
            await session.execute(statement)


@pytest.fixture
async def team(library: Library, index: Index, kolam: Kolam, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Team]:
    async with opened() as office:
        given, model, sandbox = office.services, FakeModel(), Changing()
        found = Team(office, model)

        async def hook(url: str, body: dict[str, Any], inside: bool) -> None:
            assert not inside
            found.told.append((url, body))

        monkeypatch.setattr("pulli.live.work.send", hook)
        monkeypatch.setattr("pulli.api.workspace.send", hook)
        register(given.jobs, given.store, Tools(model, sandbox, library, index, kolam, "us-east-1"))
        live = Live(
            stacks=given.stacks,
            watches=given.watches,
            sandbox=sandbox,
            room=FakeRoom(),
            model=model,
            news=None,
            exceptions=given.exceptions,
            keeping=given.keeping,
            inside=False,
            site="https://pulli.example",
            look_seconds=1,
        )
        register_live(given.jobs, live)
        async with given.store.engine.begin() as connection:
            for order in ("delete from logs", "delete from procrastinate_jobs", "delete from repositories"):
                await connection.exec_driver_sql(order)
            await connection.exec_driver_sql("update workspaces set webhook = null, keep_days = null")
        await office.hire()
        yield found


async def member(client: httpx.AsyncClient, login: str) -> int:
    members = (await client.get("/api/workspace")).json()["members"]
    return next(item["person"] for item in members if item["login"] == login)


async def wanted(client: httpx.AsyncClient, on: str, **other: Any) -> dict[str, Any]:
    asked = {
        "dot": on,
        "reason": "The bucket is empty until March",
        "owner": await member(client, "olive"),
        "expires": (today() + timedelta(days=30)).isoformat(),
    }
    return {**asked, **other}


async def test_an_exception_is_approved_by_somebody_else_and_runs_out(team: Team) -> None:
    async with team.office.of("eshan") as eshan, team.office.of("rosa") as rosa, team.office.of("olive") as olive:
        stack, dot = await team.open(eshan)
        path = f"/api/stacks/{stack}/exceptions"
        assert (await eshan.post(path, json=await wanted(eshan, dot))).status_code == 201
        assert (await eshan.post(path, json=await wanted(eshan, dot))).status_code == 409
        listed = (await rosa.get("/api/workspace/exceptions")).json()
        assert [(item["phase"], item["asked_by"], item["owner"]) for item in listed] == [("waiting", "eshan", "olive")]
        decide = f"/api/exceptions/{listed[0]['id']}/decision"
        assert (await eshan.post(decide, json={"approve": True})).status_code == 403
        before = (await rosa.get("/api/stacks")).json()["stacks"][0]
        assert "excepted" not in before["states"] and before["accepted_until"] is None
        assert (await rosa.post(decide, json={"approve": True, "answer": "Until March"})).status_code == 200
        assert (await rosa.post(decide, json={"approve": False})).status_code == 409
        shown = (await rosa.get("/api/stacks")).json()["stacks"][0]
        assert shown["states"].count("excepted") == 1 and not shown["closed"]
        assert shown["last"]["type"] == "stack.excepted"

        await olive.put("/api/workspace/webhook", json={"url": "https://hooks.example/a"})
        await team.change(update(ExceptionRow).values(expires=today() - timedelta(days=1)))
        assert "excepted" not in (await rosa.get("/api/stacks")).json()["stacks"][0]["states"]
        await team.tick()
        await team.tick()
        assert [body["text"].count("ran out") for _, body in team.told[1:]] == [1]
        assert (await rosa.get("/api/workspace/exceptions")).json()[0]["phase"] == "ended"
        done = [item["action"] for item in (await olive.get("/api/workspace/audit")).json()["entries"]]
        assert {"exception.asked", "exception.approved", "webhook.changed"} <= set(done)


async def test_nobody_approves_their_own_exception(team: Team) -> None:
    async with team.office.of("olive") as olive:
        stack, dot = await team.open(olive)
        await olive.post(f"/api/stacks/{stack}/exceptions", json=await wanted(olive, dot))
        asked = (await olive.get("/api/workspace/exceptions")).json()[0]
        refused = await olive.post(f"/api/exceptions/{asked['id']}/decision", json={"approve": True})
        assert (refused.status_code, refused.json()["message"]) == (409, "Nobody approves their own exception")
        with pytest.raises(IntegrityError, match="nobody_approves_their_own"):
            await team.change(update(ExceptionRow).values(approved=True, decider=ExceptionRow.asker))
        assert (await olive.post(f"/api/exceptions/{asked['id']}/end", json={})).status_code == 200


async def test_an_exception_needs_an_open_check_a_member_and_a_day(team: Team) -> None:
    async with team.office.of("eshan") as eshan, team.office.of("vik") as vik:
        stack, dot = await team.open(eshan)
        path = f"/api/stacks/{stack}/exceptions"
        far = (today() + timedelta(days=400)).isoformat()
        for other in ({"dot": "s3@nothing"}, {"owner": 999_999}, {"expires": far}, {"expires": today().isoformat()}):
            refused = await eshan.post(path, json=await wanted(eshan, dot, **other))
            assert refused.status_code == 409, other
        assert (await eshan.post(path, json=await wanted(eshan, dot, reason="short"))).status_code == 422
        await eshan.post(path, json=await wanted(eshan, dot))
        asked = (await vik.get("/api/workspace/exceptions")).json()[0]["id"]
        assert (await vik.post(f"/api/exceptions/{asked}/end", json={})).status_code == 403
        assert (await eshan.post(f"/api/exceptions/{asked}/end", json={})).status_code == 200


def comment(pull: int = 4, at: str = "2026-12-21T09:00:00Z", said: str = "Not ready", **more: Any) -> dict[str, Any]:
    return {
        "action": "created",
        "repository": {"full_name": "Team/Shop"},
        "issue": {"pull_request": {}},
        "comment": {
            "id": pull,
            "body": f"{MARK}\n### {said} to merge. 1 of 5 checks is open\n\n#### `stacks/shop`\n",
            "user": {"login": "github-actions[bot]"},
            "issue_url": f"https://api.github.com/repos/team/shop/issues/{pull}",
            "html_url": f"https://github.com/team/shop/pull/{pull}#issuecomment-1",
            "updated_at": at,
        },
    } | more


async def test_github_tells_about_a_gate_and_its_stack(team: Team) -> None:
    async with team.office.of("olive") as olive, team.office.of("eshan") as eshan, team.office.browser() as hub:
        stack, _ = await team.open(eshan)
        connected = await olive.post("/api/workspace/repositories", json={"name": "team/shop"})
        known = connected.json()["repositories"][0]
        assert known["address"].startswith("https://pulli.example/api/github/")
        assert (await eshan.get("/api/workspace")).json()["repositories"][0]["secret"] is None
        home = {"repository": "team/shop", "folder": "/stacks/shop/"}
        assert (await eshan.put(f"/api/stacks/{stack}/home", json=home)).status_code == 200
        assert (await eshan.put(f"/api/stacks/{stack}/home", json={"repository": "a/b"})).status_code == 409

        async def tell(given: dict[str, Any], secret: str = known["secret"], event: str = "issue_comment") -> int:
            body = json.dumps(given).encode()
            headers = {"x-hub-signature-256": signature(secret, body), "x-github-event": event}
            sent = {"content": body, "headers": {**headers, "content-type": "application/json"}}
            return (await hub.post(f"/api/github/{known['id']}", **sent)).status_code

        async def signals(client: httpx.AsyncClient) -> list[tuple[str, int]]:
            seen = (await client.get("/api/stacks")).json()["signals"]
            return [(item["title"], len(item["touches"])) for item in seen if item["source"].startswith("gate:")]

        assert await tell(comment(), secret="guessed") == 401
        assert await signals(eshan) == []
        assert await tell({"zen": "Keep it simple"}, event="ping") == 202
        assert await tell(comment()) == 202
        assert await signals(eshan) == [("Pull request 4. Not ready to merge. 1 of 5 checks is open", 1)]
        assert await tell(comment(said="Ready", at="2026-12-21T10:00:00Z")) == 202
        assert await tell(comment(at="2026-12-21T09:30:00Z")) == 202
        for odd in (
            comment(5, action="deleted"),
            comment(6, repository={"full_name": "team/other"}),
            comment(7, issue={}),
            comment(8, comment={"id": 8, "user": None, "body": "x"}),
            [],
        ):
            assert await tell(odd) == 202
        assert await signals(eshan) == [("Pull request 4. Ready to merge. 1 of 5 checks is open", 1)]

        other = (await olive.post("/api/workspace/new", json={"name": "Second"})).json()["workspace"]
        await olive.post("/api/me/workspace", json={"workspace": other})
        await olive.post("/api/workspace/repositories", json={"name": "team/shop"})
        assert await signals(olive) == []
        await olive.post("/api/me/workspace", json={"workspace": HOME})
        await olive.request("DELETE", f"/api/workspace/repositories/{known['id']}", json={})
        assert await signals(eshan) == []
        assert (await eshan.get(f"/api/stacks/{stack}")).json()["stack"]["repository"] is None
        assert await tell(comment()) == 401


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.7", "169.254.169.254", "::1", "::ffff:10.0.0.7", "fd00::1", "64:ff9b::a00:7", "0.0.0.0"],
)
async def test_a_message_never_goes_to_an_inner_address(address: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve(*_: Any, **__: Any) -> list[Any]:
        return [(0, 0, 0, "", ("93.184.215.14", 443)), (0, 0, 0, "", (address, 443))]

    monkeypatch.setattr("asyncio.base_events.BaseEventLoop.getaddrinfo", resolve)
    with pytest.raises(NotAllowed, match="public address"):
        await send("https://hooks.example/x", {}, inside=False)


async def test_a_message_goes_to_the_address_that_was_looked_at(monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve(*_: Any, **__: Any) -> list[Any]:
        return [(0, 0, 0, "", ("93.184.215.14", 443))]

    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(302 if "moved" in request.url.path else 200)

    monkeypatch.setattr("asyncio.base_events.BaseEventLoop.getaddrinfo", resolve)
    await send("https://hooks.example/x?y=1", {"text": "hello"}, False, httpx.MockTransport(answer))
    assert str(asked[0].url) == "https://93.184.215.14/x?y=1"
    assert (asked[0].headers["host"], asked[0].extensions["sni_hostname"]) == ("hooks.example", "hooks.example")
    with pytest.raises(NotDelivered, match="302"):
        await send("https://hooks.example/moved", {}, False, httpx.MockTransport(answer))


def test_only_plain_addresses_are_kept() -> None:
    for url in (
        "http://hooks.example",
        "https://me:secret@hooks.example",
        "ftp://a.example",
        "https://",
        "x",
        "https://a b",
    ):
        with pytest.raises(NotAllowed):
            readable(url, inside=False)
    assert readable("http://localhost:9000/x", inside=True)


async def test_everything_can_be_taken_along_and_then_deleted(team: Team) -> None:
    async with team.office.of("olive") as olive, team.office.of("eshan") as eshan:
        run = await team.closed(eshan)
        stack, dot = await team.open(eshan)
        await eshan.post(f"/api/stacks/{stack}/exceptions", json=await wanted(eshan, dot))
        await eshan.post(f"/api/runs/{run}/share", json={})
        await eshan.post(f"/api/runs/{run}/feedback", json={"about": "code", "words": "The name is odd"})
        await olive.put("/api/workspace/webhook", json={"url": "https://hooks.example/very-secret"})
        repository = await olive.post("/api/workspace/repositories", json={"name": "team/shop"})
        sent = await olive.get("/api/workspace/export.zip")
        with zipfile.ZipFile(io.BytesIO(sent.content)) as kept:
            assert kept.testzip() is None
            names, about = kept.namelist(), json.loads(kept.read("workspace.json"))
            events = kept.read(f"runs/{run}/events.jsonl").decode().splitlines()
            everything = b"".join(kept.read(name) for name in names)
        assert json.loads(events[0])["payload"]["request"] == "A private bucket for app logs"
        assert f"stacks/{stack}.jsonl" in names and any(name.startswith(f"runs/{run}/files/") for name in names)
        assert len(about["exceptions"]) == len(about["feedback"]) == 1
        assert b"very-secret" not in everything
        assert repository.json()["repositories"][0]["secret"].encode() not in everything

        wrong = await olive.request("DELETE", "/api/workspace", json={"name": "Another"})
        assert wrong.status_code == 409 and await team.count("runs") == 2
        name = (await olive.get("/api/workspace")).json()["name"]
        gone = await olive.request("DELETE", "/api/workspace", json={"name": name})
        assert gone.json() == {"workspace": False}
        assert {table: await team.count(table) for table in KEPT} == dict.fromkeys(KEPT, 0)
        assert (await olive.get("/api/workspace")).json()["webhook"] is None
        newest = (await olive.get("/api/workspace/audit")).json()["entries"][:2]
        assert [item["action"] for item in newest] == ["workspace.emptied", "workspace.exported"]


async def test_one_run_is_deleted_with_all_that_came_from_it(team: Team) -> None:
    async with team.office.of("olive") as olive:
        kept, going = await team.closed(olive), await olive.post("/api/runs", json={"request": "A bucket for logs"})
        stack, _ = await team.open(olive)
        run = (await olive.get(f"/api/stacks/{stack}")).json()["stack"]["run"]
        await team.change(update(RunRow).where(RunRow.id == going.json()["id"]).values(status="running"))
        busy = await olive.request("DELETE", f"/api/runs/{going.json()['id']}", json={})
        assert busy.status_code == 409
        assert (await olive.request("DELETE", f"/api/runs/{run}", json={})).status_code == 200
        assert (await olive.get(f"/api/stacks/{stack}")).status_code == 404
        assert (await olive.get(f"/api/runs/{kept}/log")).status_code == 200
        assert await team.count("stacks") == 0 and await team.count("logs") == 2


async def test_old_runs_go_away_when_a_workspace_wants_that(team: Team) -> None:
    async with team.office.of("olive") as olive:
        old, new = await team.closed(olive), await team.closed(olive)
        saved, _ = await team.open(olive)
        await team.change(update(RunRow).where(RunRow.id != new).values(created_at=func.now() - timedelta(days=40)))
        await team.tick("pulli.tidy")
        assert await team.count("runs") == 3
        await olive.put("/api/workspace/keep", json={"days": 30})
        await team.tick("pulli.tidy")
        assert (await olive.get(f"/api/runs/{old}/log")).status_code == 404
        assert (await olive.get(f"/api/stacks/{saved}")).status_code == 200
        async with team.services.store.session() as session:
            last = await session.scalar(select(AuditRow).order_by(AuditRow.id.desc()).limit(1))
        assert last and (last.action, last.who, last.subject) == ("runs.expired", "Pulli", "1 runs")


async def test_feedback_waits_for_a_person(team: Team) -> None:
    async with team.office.of("vik") as vik, team.office.of("rosa") as rosa, team.office.of("eshan") as eshan:
        run = await team.closed(eshan)
        assert (
            await vik.post(f"/api/runs/{run}/feedback", json={"about": "check", "words": "TLS is there already"})
        ).status_code == 201
        said = (await rosa.get("/api/workspace/feedback")).json()[0]
        assert (said["run"], said["said_by"], said["settled_at"]) == (run, "vik", None)
        settled = (await rosa.post(f"/api/workspace/feedback/{said['id']}/settle", json={})).json()[0]
        assert settled["settled_by"] == "rosa"


async def test_work_that_failed_is_shown_and_tried_again(team: Team) -> None:
    async with team.office.of("olive") as olive, team.office.of("eshan") as eshan:
        await olive.put("/api/workspace/webhook", json={"url": "https://hooks.example/a"})
        run = await team.closed(eshan)
        async with team.services.store.engine.begin() as connection:
            await connection.exec_driver_sql("delete from procrastinate_jobs")
        await team.services.jobs.configure_task("pulli.run", queue=RUNS, lock=run).defer_async(name=run)
        async with team.services.store.engine.begin() as connection:
            await connection.exec_driver_sql("update procrastinate_jobs set status = 'failed'")
        failed = (await olive.get("/api/workspace/work")).json()["failed"]
        assert [(item["kind"], item["run"], item["name"]) for item in failed] == [
            ("run", run, "A private bucket for app logs")
        ]
        other = (await olive.post("/api/workspace/new", json={"name": "Second"})).json()["workspace"]
        await olive.post("/api/me/workspace", json={"workspace": other})
        assert (await olive.get("/api/workspace/work")).json()["failed"] == []
        assert (await olive.request("DELETE", f"/api/workspace/work/{failed[0]['id']}", json={})).status_code == 404
        await olive.post("/api/me/workspace", json={"workspace": HOME})
        again = await olive.post(f"/api/workspace/work/{failed[0]['id']}/again", json={})
        assert (again.json()["failed"], again.json()["waiting"]) == ([], 0)
        await team.work(RUNS)
        assert (await olive.get("/api/workspace/work")).json()["failed"] == []


async def test_somebody_can_take_their_account_away(team: Team) -> None:
    async with team.office.of("olive") as olive, team.office.of("vik") as vik:
        assert (await olive.request("DELETE", "/api/me", json={})).status_code == 409
        assert (await vik.request("DELETE", "/api/me", json={})).status_code == 200
        assert (await vik.get("/api/me")).json()["person"] is None
        logins = [item["login"] for item in (await olive.get("/api/workspace")).json()["members"]]
        assert logins == ["olive", "eshan", "rosa"]
    async with team.services.store.session() as session:
        assert await session.scalar(select(WorkspaceRow.id).where(WorkspaceRow.id == HOME)) == HOME


async def test_somebody_who_was_removed_is_forgotten(team: Team) -> None:
    async with team.office.of("olive") as olive:
        people = {item["login"]: item["person"] for item in (await olive.get("/api/workspace")).json()["members"]}
        await olive.request("DELETE", f"/api/workspace/members/{people['vik']}", json={})
        await team.services.keeping.tidy()
        async with team.services.store.session() as session:
            left = set(await session.scalars(select(PersonRow.login).where(~PersonRow.guest)))
        assert left == {"you", "olive", "eshan", "rosa"}


async def test_a_person_leaves_every_workspace_or_none(team: Team) -> None:
    async with team.office.of("olive") as olive, team.office.of("eshan") as eshan:
        people = {item["login"]: item["person"] for item in (await olive.get("/api/workspace")).json()["members"]}
        await olive.put(f"/api/workspace/members/{people['eshan']}", json={"role": "owner"})
        assert (await olive.post("/api/workspace/new", json={"name": "Second"})).status_code == 201
        refused = await olive.request("DELETE", "/api/me", json={})
        assert refused.json()["message"] == "You are the only Owner of Second"
        logins = [item["login"] for item in (await eshan.get("/api/workspace")).json()["members"]]
        assert "olive" in logins


async def test_a_new_account_does_not_approve_what_the_old_one_asked(team: Team) -> None:
    async with team.office.of("olive") as olive:
        async with team.office.of("eshan") as eshan:
            stack, dot = await team.open(eshan)
            assert (
                await eshan.post(f"/api/stacks/{stack}/exceptions", json=await wanted(eshan, dot))
            ).status_code == 201
            await eshan.request("DELETE", "/api/me", json={})
        await olive.post("/api/workspace/members", json={"login": "eshan", "role": "owner"})
        async with team.office.of("eshan") as eshan:
            asked = (await eshan.get("/api/workspace/exceptions")).json()[0]
            refused = await eshan.post(f"/api/exceptions/{asked['id']}/decision", json={"approve": True})
            assert refused.json()["message"] == "Nobody approves their own exception"


async def test_an_unfinished_part_stays_off_until_somebody_wants_it() -> None:
    async with opened(unfinished="") as office, office.of("olive") as olive:
        refused = await olive.post("/api/workspace/repositories", json={"name": "team/shop"})
        assert (refused.status_code, refused.json()["message"]) == (409, "Repositories cannot be connected here yet")
        assert (await olive.get("/api/workspace")).json()["hearing"] == "not yet"
    with pytest.raises(ValueError, match="unfinished"):
        Settings(unfinished="github-webhok")
