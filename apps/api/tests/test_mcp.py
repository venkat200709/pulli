from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from pulli.library import Library
from pulli.mcp import Desk, server
from pulli.seal import Kolam
from pulli.settings import Settings
from tests.desk import desk
from tests.fakes import KMS, TLS, FakeModel, block, fenced
from tests.test_actions import NEAR

OPEN = "\n".join([block(""), TLS, KMS])


@pytest.fixture
def home(tmp_path: Path) -> Path:
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra/main.tf").write_text(OPEN)
    return tmp_path


def offered(home: Path, library: Library, kolam: Kolam, *answers: str) -> Client:
    return Client(server(desk=Desk(home, Settings(), lambda _: desk(library, kolam, FakeModel(*answers)))))


async def test_the_three_actions_are_offered_and_write_nothing(home: Path, library: Library, kolam: Kolam) -> None:
    async with offered(home, library, kolam) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == {"check", "fix", "gen"}
    assert all(tool.annotations and tool.annotations.read_only_hint for tool in tools)


async def test_a_check_says_what_is_open(home: Path, library: Library, kolam: Kolam) -> None:
    said: list[str | None] = []

    async def heard(progress: float, total: float | None, message: str | None) -> None:
        said.append(message)

    async with offered(home, library, kolam) as client:
        result: Any = await client.call_tool("check", {"folder": "infra"}, progress_callback=heard)
    assert result.structured_content["verdict"]["headline"] == "1 of 4 checks is open"
    assert "Planning with Terraform" in said


async def test_a_repair_returns_the_files_and_leaves_them_alone(home: Path, library: Library, kolam: Kolam) -> None:
    async with offered(home, library, kolam, fenced(NEAR)) as client:
        result: Any = await client.call_tool("fix", {"folder": "infra"})
    assert "public_access_block" in result.structured_content["files"]["main.tf"]
    assert (home / "infra/main.tf").read_text() == OPEN


@pytest.mark.parametrize("folder", ["..", "/etc", "infra/../..", "none"])
async def test_other_folders_stay_closed(home: Path, library: Library, kolam: Kolam, folder: str) -> None:
    async with offered(home, library, kolam) as client:
        result: Any = await client.call_tool("check", {"folder": folder})
    assert result.is_error and any(said in result.content[0].text for said in ("outside", "There is no", "link"))
