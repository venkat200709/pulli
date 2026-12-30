import json
from collections.abc import AsyncIterator
from datetime import date

import httpx
import pytest
from fastapi.routing import RouteContext, iter_route_contexts

from pulli.accounts.roles import HOME, RIGHTS, Right
from pulli.api.access import LACKS, Needs, anyone
from pulli.library import Library
from pulli.live.rows import ExceptionRow
from pulli.names import new_id
from pulli.pipeline import Tools
from pulli.queue import RUNS
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from pulli.worker import register
from tests.fakes import CLOSED, READING, FakeModel, FakeSandbox, fenced
from tests.office import STAFF, Office, opened
from tests.test_api import schema

__all__ = ["schema"]
pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]

ANYONE = {
    "GET /api/live",
    "GET /api/health",
    "GET /api/library",
    "GET /api/benchmarks",
    "GET /api/benchmarks/{name}/{run}",
    "GET /api/me",
    "POST /api/me/workspace",
    "GET /api/sign-in",
    "GET /api/sign-in/done",
    "POST /api/sign-out",
    "DELETE /api/me",
    "POST /api/github/{repository}",
    "GET /api/shared/{token}/log",
    "GET /api/shared/{token}/stream",
    "GET /api/shared/{token}/map/{number}",
    "GET /api/shared/{token}/{kept}",
}
NEEDS: dict[Right, set[str]] = {
    "read": {
        "GET /api/runs",
        "GET /api/runs/{run}/log",
        "GET /api/runs/{run}/stream",
        "GET /api/runs/{run}/map/{number}",
        "GET /api/runs/{run}/{kept}",
        "GET /api/runs/{run}/share",
        "GET /api/runs/{run}/stack",
        "GET /api/stacks",
        "GET /api/stacks/{stack}",
        "GET /api/watches/{watch}/log",
        "GET /api/watches/{watch}/stream",
        "GET /api/workspace",
        "POST /api/workspace/leave",
        "GET /api/workspace/exceptions",
        "POST /api/exceptions/{exception}/end",
        "POST /api/runs/{run}/feedback",
    },
    "build": {
        "POST /api/runs",
        "POST /api/runs/check",
        "POST /api/runs/{run}/repair",
        "POST /api/runs/{run}/revise",
        "POST /api/runs/{run}/answer",
        "POST /api/runs/{run}/continue",
        "POST /api/runs/{run}/share",
        "DELETE /api/runs/{run}/share",
        "POST /api/runs/{run}/stack",
        "DELETE /api/stacks/{stack}",
        "POST /api/stacks/{stack}/check",
        "POST /api/stacks/{stack}/repair",
        "POST /api/stacks/{stack}/watch",
        "POST /api/watches/{watch}/wish",
        "PUT /api/stacks/{stack}/home",
        "POST /api/stacks/{stack}/exceptions",
    },
    "review": {
        "GET /api/workspace/audit",
        "GET /api/workspace/feedback",
        "POST /api/workspace/feedback/{number}/settle",
        "POST /api/exceptions/{exception}/decision",
    },
    "own": {
        "PUT /api/workspace",
        "DELETE /api/workspace",
        "PUT /api/workspace/webhook",
        "PUT /api/workspace/keep",
        "GET /api/workspace/export.zip",
        "POST /api/workspace/repositories",
        "DELETE /api/workspace/repositories/{repository}",
        "GET /api/workspace/work",
        "POST /api/workspace/work/{job}/again",
        "DELETE /api/workspace/work/{job}",
        "DELETE /api/runs/{run}",
        "POST /api/workspace/new",
        "POST /api/workspace/members",
        "PUT /api/workspace/members/{person}",
        "DELETE /api/workspace/members/{person}",
    },
}
LAST = "DELETE /api/runs/{run}"
ROUTES = sorted(
    ((route, right) for right, routes in NEEDS.items() for route in routes), key=lambda item: item[0] == LAST
)


class Place:
    def __init__(self, office: Office, names: dict[str, str]) -> None:
        self.office, self.names = office, names

    async def ask(self, client: httpx.AsyncClient, route: str) -> httpx.Response:
        method, path = route.split(" ")
        url = path.format(**self.names)
        return await (client.get(url) if method == "GET" else client.request(method, url, json={}))


async def excepted(office: Office, stack: str) -> str:
    exception = new_id()
    async with office.services.store.session.begin() as session:
        given = {"dot": "a", "title": "a", "resource": "a", "reason": "a", "owner": "a", "asked_by": "a"}
        session.add(ExceptionRow(id=exception, stack=stack, expires=date.max, asker=0, **given))
    return exception


@pytest.fixture
async def place(library: Library, index: Index, kolam: Kolam) -> AsyncIterator[Place]:
    async with opened() as office:
        given = office.services
        model = FakeModel(json.dumps(READING), fenced(CLOSED))
        register(given.jobs, given.store, Tools(model, FakeSandbox(), library, index, kolam, "us-east-1"))
        await office.hire()
        async with office.of("olive") as olive:
            run = (await olive.post("/api/runs", json={"request": "A private bucket for app logs"})).json()["id"]
            await given.jobs.run_worker_async(queues=[RUNS], wait=False, install_signal_handlers=False)
            stack = (await olive.post(f"/api/runs/{run}/stack", json={})).json()["stack"]
            watch = await given.watches.start(stack, 9)
            await given.watches.end(watch, "It was stopped")
            exception = await excepted(office, stack)
            nobody = {
                "person": "999999999",
                "number": "0",
                "kept": "report.json",
                "job": "0",
                "repository": "aaaa-aaaa",
            }
            yield Place(office, {"run": run, "stack": stack, "watch": watch, "exception": exception, **nobody})


def declared(route: RouteContext) -> set[str]:
    found: set[str] = set()
    waiting = [route.dependant]
    while waiting:
        item = waiting.pop()
        if isinstance(item.call, Needs):
            found.add(item.call.right)
        elif item.call is anyone:
            found.add("anyone")
        waiting += item.dependencies
    return found


async def test_every_route_says_who_may_use_it() -> None:
    async with opened() as office:
        said = {
            f"{method} {route.path}": declared(route)
            for route in iter_route_contexts(office.app.routes)
            if (route.path or "") != "/api/openapi.json"
            for method in route.methods or ()
        }
    wanted = {name: {"anyone"} for name in ANYONE} | {name: {right} for name, right in ROUTES}
    assert said == wanted


async def test_every_role_on_every_route(place: Place) -> None:
    wrong: list[str] = []
    for route, right in ROUTES:
        await place.office.hire()
        async with place.office.browser() as client:
            if (await place.ask(client, route)).status_code != 401:
                wrong.append(f"{route} answers somebody who is not signed in")
        for login, role in reversed(STAFF.items()):
            async with place.office.of(login) as client:
                answer = await place.ask(client, route)
            denied = answer.status_code == 403 and answer.json()["message"] == LACKS[right]
            if denied == (right in RIGHTS[role]) or answer.status_code in {401, 500}:
                wrong.append(f"{route} answers {answer.status_code} to the {role}")
    assert not wrong


async def test_no_role_elsewhere_opens_anything_here(place: Place) -> None:
    async with place.office.of("olive") as olive:
        other = (await olive.post("/api/workspace/new", json={"name": "Elsewhere"})).json()["workspace"]
        await olive.post("/api/me/workspace", json={"workspace": other})
        await olive.post("/api/workspace/members", json={"login": "sam", "role": "owner"})
    async with place.office.of("sam") as sam:
        assert (await sam.get("/api/me")).json()["workspace"] == other != HOME
        for route, _ in ROUTES:
            if any(name in route for name in ("{run}", "{stack}", "{watch}", "{exception}")):
                assert (await place.ask(sam, route)).status_code == 404, route
        for path, kept in (("/api/runs", "runs"), ("/api/stacks", "stacks")):
            assert (await sam.get(path)).json()[kept] == []
