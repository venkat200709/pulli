import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Literal, Protocol

Mode = Literal["validate", "judge"]
KILLED = 137
OnStep = Callable[[str, float], Awaitable[None]]

LIMITS = (
    *("--rm", "--init", "--interactive", "--read-only"),
    *("--network", "none", "--user", "10001:10001", "--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
    *("--cpus", "2", "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256"),
    *("--tmpfs", "/work:rw,noexec,nosuid,size=256m,uid=10001,gid=10001"),
    *("--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"),
)


class SandboxUnavailable(Exception):
    pass


class ToolFault(Exception):
    pass


class SandboxTimeout(Exception):
    pass


class Sandbox(Protocol):
    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]: ...


class DockerSandbox:
    def __init__(self, image: str, seconds: int, prefix: str = "pulli") -> None:
        self.image = image
        self.seconds = seconds
        self.prefix = prefix

    async def _drain(self, stream: asyncio.StreamReader, on_step: OnStep) -> str:
        said = ""
        async for line in stream:
            text = line.decode(errors="replace")
            if text.startswith('{"step"'):
                step = json.loads(text)
                await on_step(step["step"], step["seconds"])
            else:
                said = (said + text)[-2000:]
        return said

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        name = f"{self.prefix}-{uuid.uuid4().hex[:12]}"
        pipe = asyncio.subprocess.PIPE
        try:
            process = await asyncio.create_subprocess_exec(
                "docker",
                "run",
                "--name",
                name,
                *LIMITS,
                "--env",
                f"PULLI_SECONDS={self.seconds + 5}",
                self.image,
                mode,
                stdin=pipe,
                stdout=pipe,
                stderr=pipe,
                limit=1 << 20,
            )
        except FileNotFoundError as error:
            raise SandboxUnavailable("Docker is not installed") from error
        assert process.stdin and process.stdout and process.stderr
        try:
            async with asyncio.timeout(self.seconds):
                process.stdin.write(json.dumps(given).encode())
                process.stdin.write_eof()
                said, output = await asyncio.gather(self._drain(process.stderr, on_step), process.stdout.read())
                await process.wait()
        except TimeoutError as error:
            raise SandboxTimeout(f"The tools were stopped after {self.seconds} seconds") from error
        finally:
            if process.returncode is None:
                await self._kill(name)
                await process.wait()
        if process.returncode == KILLED:
            raise SandboxTimeout("The tools were stopped, because the code needed more memory than they may use")
        if not output:
            raise SandboxUnavailable(said.strip() or f"The sandbox ended with code {process.returncode}")
        return json.loads(output)

    async def _kill(self, name: str) -> None:
        null = asyncio.subprocess.DEVNULL
        killer = await asyncio.create_subprocess_exec("docker", "kill", name, stdout=null, stderr=null)
        await killer.wait()
