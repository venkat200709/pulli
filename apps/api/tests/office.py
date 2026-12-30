from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx

from pulli.accounts.roles import HOME
from pulli.api.app import create_app
from pulli.settings import Settings
from tests.recorded.github import CLIENT, SECRET, github
from tests.test_store import URL

ADDRESS = "https://pulli.example"
STAFF = {"olive": "owner", "eshan": "engineer", "rosa": "reviewer", "vik": "viewer"}


class Office:
    def __init__(self, app: Any, hub: httpx.AsyncClient) -> None:
        self.app, self.hub = app, hub
        self.services = app.state.services

    @asynccontextmanager
    async def browser(self) -> AsyncIterator[httpx.AsyncClient]:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(self.app), base_url=ADDRESS) as client:
            yield client

    async def through(self, client: httpx.AsyncClient, login: str, then: str = "/") -> httpx.Response:
        sent = await client.get("/api/sign-in", params={"then": then})
        door = urlsplit(sent.headers["location"])
        query = urlencode([*parse_qsl(door.query), ("login", login)])
        back = await self.hub.get(f"{door.path}?{query}")
        return await client.get(back.headers["location"])

    @asynccontextmanager
    async def of(self, login: str) -> AsyncIterator[httpx.AsyncClient]:
        async with self.browser() as client:
            assert (await self.through(client, login)).headers["location"] == "/"
            yield client

    async def hire(self) -> None:
        async with self.of("olive") as olive:
            for login, role in STAFF.items():
                if login != "olive":
                    added = await olive.post("/api/workspace/members", json={"login": login, "role": role})
                    assert added.status_code == 201, added.text


@asynccontextmanager
async def opened(**given: Any) -> AsyncIterator[Office]:
    usual = {
        "github_client": CLIENT,
        "github_secret": SECRET,
        "github_url": "https://github.test",
        "github_api": "https://github.test",
        "owners": "Olive",
        "runs_per_minute": 1000,
        "requests_per_minute": 100_000,
        "unfinished": "github-webhook",
    }
    settings = Settings(database_url=URL, public_url=ADDRESS, **{**usual, **given})
    app = create_app(settings)
    transport = httpx.ASGITransport(github())
    services = app.state.services
    services.github.transport = transport
    services.doors.per_minute = services.lookups.per_minute = 10_000
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="https://github.test") as hub,
    ):
        async with services.store.engine.begin() as connection:
            await connection.exec_driver_sql("truncate procrastinate_jobs cascade")
            await connection.exec_driver_sql("delete from people where github is not null")
            await connection.exec_driver_sql(f"delete from workspaces where id <> '{HOME}'")
        yield Office(app, hub)
