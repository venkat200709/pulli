import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from pulli.live.watchroom import RemoteWatchroom
from pulli.remote import RemoteSandbox
from pulli.runner import runner
from pulli.sandbox import DockerSandbox, Mode, OnStep, SandboxTimeout, SandboxUnavailable
from tests.fakes import CLOSED, FakeSandbox
from tests.rooms import FakeRoom

WATCH = "abcd-2345"


class Failing:
    def __init__(self) -> None:
        self.error: Exception = SandboxTimeout("too slow")

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        await on_step("init", 0.1)
        raise self.error

    async def tools(self) -> dict[str, str]:
        raise self.error


@asynccontextmanager
async def served(sandbox: Any, socket: Path, room: FakeRoom | None = None) -> AsyncIterator[str]:
    server = uvicorn.Server(uvicorn.Config(runner(sandbox, room), uds=str(socket), log_level="error"))
    task = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:
            await asyncio.sleep(0.01)
    try:
        yield str(socket)
    finally:
        server.should_exit = True
        await task


async def ask(remote: RemoteSandbox, seen: list[str]) -> dict[str, Any]:
    async def note(step: str, seconds: float) -> None:
        seen.append(step)

    return await remote.run("validate", {"files": {"main.tf": CLOSED}}, note)


async def test_steps_and_the_result_cross_the_socket(tmp_path: Path) -> None:
    async with served(FakeSandbox(), tmp_path / "r.sock") as socket:
        remote, seen = RemoteSandbox(socket, 5), []
        result = await ask(remote, seen)
        assert (seen, result["ok"]) == (["validate"], True)
        assert await remote.tools() == await FakeSandbox().tools()


@pytest.mark.parametrize("error", [SandboxTimeout("too slow"), SandboxUnavailable("no Docker")])
async def test_failures_keep_their_meaning(tmp_path: Path, error: Exception) -> None:
    failing = Failing()
    failing.error = error
    async with served(failing, tmp_path / "r.sock") as socket:
        with pytest.raises(type(error), match=str(error)):
            await ask(RemoteSandbox(socket, 5), [])
        with pytest.raises(SandboxUnavailable, match=str(error)):
            await RemoteSandbox(socket, 5).tools()


async def test_a_fault_in_the_runner_ends_the_wait(tmp_path: Path) -> None:
    failing = Failing()
    failing.error = KeyError("plan")
    async with served(failing, tmp_path / "r.sock") as socket, asyncio.timeout(4):
        with pytest.raises(SandboxUnavailable, match="fault of its own"):
            await ask(RemoteSandbox(socket, 5), [])


async def test_a_missing_runner_is_told_plainly(tmp_path: Path) -> None:
    with pytest.raises(SandboxUnavailable, match="not answering"):
        await ask(RemoteSandbox(str(tmp_path / "none.sock"), 5), [])
    with pytest.raises(SandboxUnavailable, match="not answering"):
        await RemoteWatchroom(str(tmp_path / "none.sock")).alive(WATCH)


async def test_a_watch_crosses_the_socket(tmp_path: Path) -> None:
    room, notes = FakeRoom(), []

    async def note(line: dict[str, Any]) -> None:
        notes.append(line)

    async with served(FakeSandbox(), tmp_path / "r.sock", room) as socket:
        remote = RemoteWatchroom(socket)
        assert await remote.begin(WATCH) == "AWS Emulator test"
        assert await remote.alive(WATCH)
        assert (await remote.tell(WATCH, "deploy", {"files": {"main.tf": CLOSED}}, note))["ok"]
        assert notes == [{"parts": 4}, {"part": "aws_s3_bucket.logs", "seconds": 1}]
        await remote.sweep([WATCH])
        assert room.open == {WATCH}
        await remote.end(WATCH)
        assert not await remote.alive(WATCH)
        with pytest.raises(SandboxUnavailable, match="stopped before"):
            await remote.tell(WATCH, "look", {})


async def test_only_a_watch_id_reaches_docker(tmp_path: Path) -> None:
    async with served(FakeSandbox(), tmp_path / "r.sock", FakeRoom()) as socket:
        for name in ("--help", "abcd-2345;id", "pg"):
            with pytest.raises(SandboxUnavailable, match="refused"):
                await RemoteWatchroom(socket).begin(name)


@pytest.mark.parametrize(
    ("said", "told"),
    [
        ("Error response from daemon: No such image: pulli/sandbox:local", "Build pulli/sandbox:local first"),
        ("Cannot connect to the Docker daemon at unix:///var/run/docker.sock.", "Docker is not answering"),
    ],
)
async def test_a_missing_sandbox_is_told_in_plain_words(monkeypatch: pytest.MonkeyPatch, said: str, told: str) -> None:
    async def refused(*_: object) -> tuple[int, str, str]:
        return 1, "", said

    monkeypatch.setattr("pulli.sandbox.docker", refused)
    with pytest.raises(SandboxUnavailable) as error:
        await DockerSandbox("pulli/sandbox:local", 1).tools()
    assert str(error.value) == told
