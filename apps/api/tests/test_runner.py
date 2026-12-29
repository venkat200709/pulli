import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from pulli.runner import RemoteSandbox, runner
from pulli.sandbox import Mode, OnStep, SandboxTimeout, SandboxUnavailable
from tests.fakes import CLOSED, FakeSandbox


class Failing:
    def __init__(self) -> None:
        self.error: Exception = SandboxTimeout("too slow")

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        await on_step("init", 0.1)
        raise self.error


async def served(sandbox: Any, socket: Path) -> AsyncIterator[RemoteSandbox]:
    server = uvicorn.Server(uvicorn.Config(runner(sandbox), uds=str(socket), log_level="error"))
    task = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:
            await asyncio.sleep(0.01)
    yield RemoteSandbox(str(socket), 5)
    server.should_exit = True
    await task


async def ask(remote: RemoteSandbox, seen: list[str]) -> dict[str, Any]:
    async def note(step: str, seconds: float) -> None:
        seen.append(step)

    return await remote.run("validate", {"files": {"main.tf": CLOSED}}, note)


async def test_steps_and_the_result_cross_the_socket(tmp_path: Path) -> None:
    async for remote in served(FakeSandbox(), tmp_path / "r.sock"):
        seen: list[str] = []
        result = await ask(remote, seen)
        assert (seen, result["ok"]) == (["validate"], True)


@pytest.mark.parametrize("error", [SandboxTimeout("too slow"), SandboxUnavailable("no Docker")])
async def test_failures_keep_their_meaning(tmp_path: Path, error: Exception) -> None:
    failing = Failing()
    failing.error = error
    async for remote in served(failing, tmp_path / "r.sock"):
        with pytest.raises(type(error), match=str(error)):
            await ask(remote, [])


async def test_a_missing_runner_is_told_plainly(tmp_path: Path) -> None:
    with pytest.raises(SandboxUnavailable, match="not answering"):
        await ask(RemoteSandbox(str(tmp_path / "none.sock"), 5), [])
