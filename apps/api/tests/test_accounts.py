from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, text, update
from sqlalchemy.exc import DBAPIError

from pulli.accounts.rows import SessionRow
from pulli.api.app import create_app
from pulli.api.site import Unsafe
from pulli.settings import Settings
from tests.office import ADDRESS, Office, opened
from tests.test_api import schema

__all__ = ["schema"]
pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]


@pytest.fixture
async def office() -> AsyncIterator[Office]:
    async with opened() as found:
        yield found


async def me(client: httpx.AsyncClient) -> dict[str, Any]:
    return (await client.get("/api/me")).json()


async def gone(client: httpx.AsyncClient, path: str) -> httpx.Response:
    return await client.request("DELETE", path, json={})


async def actions(client: httpx.AsyncClient) -> list[tuple[str, str, str]]:
    page = (await client.get("/api/workspace/audit")).json()
    return [(item["who"], item["action"], item["subject"]) for item in page["entries"]]


async def test_somebody_signs_in_and_out(office: Office) -> None:
    async with office.browser() as client:
        assert (await me(client))["person"] is None
        assert (await client.get("/api/runs")).status_code == 401
        landed = await office.through(client, "olive", then="/runs?words=logs")
        assert (landed.status_code, landed.headers["location"]) == (303, "/runs?words=logs")
        kept = next(value for value in landed.headers.get_list("set-cookie") if value.startswith("__Host-pulli="))
        assert all(part in kept for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
        found = await me(client)
        assert (found["login"], found["role"], found["sign_in"]) == ("olive", "owner", True)
        token = client.cookies["__Host-pulli"]
        assert (await client.post("/api/sign-out", json={})).status_code == 200
        client.cookies.set("__Host-pulli", token, domain="pulli.example")
        assert (await client.get("/api/runs")).status_code == 401


async def test_signing_out_everywhere_ends_every_session(office: Office) -> None:
    async with office.of("olive") as here, office.of("olive") as there:
        assert (await there.post("/api/sign-out", json={"everywhere": True})).status_code == 200
        assert (await here.get("/api/runs")).status_code == 401


async def test_a_stranger_is_turned_away(office: Office) -> None:
    async with office.of("olive"), office.browser() as client:
        assert (await office.through(client, "sam")).headers["location"] == "/sign-in?problem=not-invited"
        assert (await client.get("/api/runs")).status_code == 401


async def test_without_an_owner_the_first_person_learns_how_to_become_one() -> None:
    async with opened(owners="") as office, office.browser() as client:
        assert (await office.through(client, "olive")).headers["location"] == "/sign-in?problem=no-owner"
        assert (await client.get("/api/runs")).status_code == 401
    async with opened() as office, office.of("olive") as client:
        assert (await me(client))["role"] == "owner"


async def test_a_code_from_another_browser_does_not_sign_in(office: Office) -> None:
    async with office.browser() as mine, office.browser() as theirs:
        await theirs.get("/api/sign-in")
        sent = await mine.get("/api/sign-in")
        code = await office.hub.get(f"{sent.headers['location']}&login=olive")
        stolen = await theirs.get(code.headers["location"])
        assert stolen.headers["location"] == "/sign-in?problem=old"
        assert (await me(theirs))["person"] is None


async def test_a_code_works_once(office: Office) -> None:
    async with office.browser() as client:
        sent = await client.get("/api/sign-in")
        door = dict(client.cookies)
        back = (await office.hub.get(f"{sent.headers['location']}&login=olive")).headers["location"]
        assert (await client.get(back)).headers["location"] == "/"
        for name, value in door.items():
            client.cookies.set(name, value, domain="pulli.example")
        assert (await client.get(back)).headers["location"] == "/sign-in?problem=refused"


@pytest.mark.parametrize("then", ["//evil.example", "/\\evil.example", "https://evil.example", "/a\nb", "runs"])
async def test_sign_in_never_leads_to_another_site(office: Office, then: str) -> None:
    async with office.browser() as client:
        assert (await office.through(client, "olive", then=then)).headers["location"] == "/"


async def test_a_session_ends_when_it_is_old_or_unused(office: Office) -> None:
    for column, days in ((SessionRow.used_at, 8), (SessionRow.started_at, 31)):
        async with office.of("olive") as client:
            assert (await client.get("/api/runs")).status_code == 200
            async with office.services.store.session.begin() as session:
                await session.execute(update(SessionRow).values({column: func.now() - timedelta(days=days)}))
            assert (await client.get("/api/runs")).status_code == 401


async def test_the_session_is_not_kept_in_a_form_that_can_be_used(office: Office) -> None:
    async with office.of("olive") as client:
        token = client.cookies["__Host-pulli"]
        async with office.services.store.session() as session:
            kept = (await session.execute(text("select digest from sessions"))).scalars().all()
        assert kept and token not in kept


async def test_an_owner_adds_changes_and_removes_members(office: Office) -> None:
    async with office.of("olive") as olive:
        added = await olive.post("/api/workspace/members", json={"login": "@Eshan", "role": "viewer"})
        eshan = next(item for item in added.json()["members"] if item["login"] == "eshan")
        assert (eshan["role"], eshan["seen_at"]) == ("viewer", None)
        nobody = await olive.post("/api/workspace/members", json={"login": "nobody-here", "role": "viewer"})
        assert nobody.status_code == 422 and "nobody-here" in nobody.json()["message"]
        strange = await olive.post("/api/workspace/members", json={"login": "../user", "role": "viewer"})
        assert strange.json()["message"] == "This is not a GitHub name"
        path = f"/api/workspace/members/{eshan['person']}"
        async with office.of("eshan") as client:
            assert (await client.post("/api/runs", json={"request": "A bucket for logs"})).status_code == 403
            assert (await olive.put(path, json={"role": "engineer"})).status_code == 200
            assert (await client.post("/api/runs", json={"request": "A bucket for logs"})).status_code == 201
            assert (await gone(olive, path)).status_code == 200
            assert (await client.get("/api/runs")).status_code == 403
        assert (await actions(olive))[:3] == [
            ("olive", "member.removed", "eshan"),
            ("olive", "member.role", "eshan"),
            ("olive", "member.added", "eshan"),
        ]


async def test_a_workspace_keeps_an_owner_who_can_sign_in(office: Office) -> None:
    async with office.of("olive") as olive:
        mine = f"/api/workspace/members/{(await me(olive))['person']}"
        await olive.post("/api/workspace/members", json={"login": "eshan", "role": "owner"})
        for tried in (
            await olive.put(mine, json={"role": "viewer"}),
            await gone(olive, mine),
            await olive.post("/api/workspace/leave", json={}),
        ):
            assert tried.status_code == 409, tried.text
        async with office.of("eshan"):
            assert (await olive.post("/api/workspace/leave", json={})).status_code == 200


async def test_workspaces_do_not_see_each_other(office: Office) -> None:
    async with office.of("olive") as olive:
        run = (await olive.post("/api/runs", json={"request": "A bucket for payroll files"})).json()["id"]
        other = (await olive.post("/api/workspace/new", json={"name": "Second"})).json()["workspace"]
        await olive.post("/api/me/workspace", json={"workspace": other})
        await olive.post("/api/workspace/members", json={"login": "eshan", "role": "owner"})
        assert (await olive.get("/api/runs")).json()["runs"] == []
        assert (await olive.get(f"/api/runs/{run}/log")).status_code == 200
        async with office.of("eshan") as eshan:
            assert (await eshan.get("/api/runs")).json()["runs"] == []
            for path in ("log", "stream", "share", "stack", "map/0", "report.json"):
                found = await eshan.get(f"/api/runs/{run}/{path}")
                assert (found.status_code, found.json()["message"]) == (404, "There is no run with this ID")
            assert (await eshan.post("/api/me/workspace", json={"workspace": "home"})).status_code == 404


async def test_the_audit_log_cannot_be_changed(office: Office) -> None:
    async with office.of("olive"):
        for order in ("update audit set who = 'nobody'", "delete from audit", "truncate audit"):
            with pytest.raises(DBAPIError, match="append-only"):
                async with office.services.store.session.begin() as session:
                    await session.execute(text(order))


def test_without_sign_in_pulli_stays_on_this_computer() -> None:
    with pytest.raises(Unsafe, match="localhost"):
        create_app(Settings(public_url=ADDRESS, github_client="", github_secret=""))


async def test_another_name_for_this_computer_is_refused() -> None:
    app = create_app(Settings(github_client="", github_secret=""))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://evil.example") as client:
        assert (await client.get("/api/library")).status_code == 421
        assert (await client.get("/api/library", headers={"host": "api:8000"})).status_code == 200
        named = {"host": "api:8000", "x-forwarded-host": "evil.example"}
        assert (await client.get("/api/library", headers=named)).status_code == 421
