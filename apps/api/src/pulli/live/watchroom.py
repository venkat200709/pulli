import asyncio
import json
import re
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any, Literal, Protocol

import httpx

from pulli.sandbox import BOX, SandboxUnavailable, docker

Command = Literal["deploy", "look", "make_public"]
Note = Callable[[dict[str, Any]], Awaitable[None]]

IDLE_SECONDS = 900
COMMAND_SECONDS = 420
FORGOTTEN_SECONDS = IDLE_SECONDS + 300
LABEL, SINCE = "pulli.watch", "pulli.since"
CONNECTION = "/connection/9297"
NAME = re.compile(r"[a-z2-9]{4}-[a-z2-9]{4}")
AWS_EMULATOR = {
    "endpoint": "https://127.0.0.1:9297",
    "provider": {
        "shared_credentials_files": [f"{CONNECTION}/emulator_credentials"],
        "custom_ca_bundle": f"{CONNECTION}/ca.pem",
    },
    "client": {"verify": f"{CONNECTION}/ca.pem"},
    "environment": {"AWS_SHARED_CREDENTIALS_FILE": f"{CONNECTION}/emulator_credentials"},
}


async def silent(line: dict[str, Any]) -> None:
    return None


class Watchroom(Protocol):
    async def begin(self, watch: str) -> str: ...

    async def alive(self, watch: str) -> bool: ...

    async def tell(
        self, watch: str, command: Command, given: dict[str, Any], note: Note = silent
    ) -> dict[str, Any]: ...

    async def end(self, watch: str) -> None: ...

    async def sweep(self, keep: Sequence[str]) -> None: ...


async def _done(*args: str) -> str:
    code, said, error = await docker(*args, seconds=60)
    if code:
        raise SandboxUnavailable(error.strip()[-300:] or "Docker refused a command")
    return said.strip()


class DockerWatchroom:
    def __init__(self, sandbox: str, emulator: str) -> None:
        self.sandbox = sandbox
        self.emulator = emulator

    def _names(self, watch: str) -> tuple[str, str, str]:
        if not NAME.fullmatch(watch):
            raise ValueError("not a watch")
        return f"pulli-emulator-{watch}", f"pulli-watch-{watch}", f"pulli-connection-{watch}"

    async def begin(self, watch: str) -> str:
        emulator, watcher, connection = self._names(watch)
        await self.end(watch)
        label = ("--label", f"{LABEL}={watch}")
        await _done("volume", "create", *label, "--label", f"{SINCE}={int(time.time())}", connection)
        await _done(
            *("run", "--detach", "--rm", "--init", "--name", emulator, *label, "--network", "none"),
            *("--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "512"),
            *("--cpus", "2", "--memory", "2g", "--memory-swap", "2g"),
            *("--volume", f"{connection}:/home/emulator/.aws/emulator"),
            *(self.emulator, "--idle-timeout", str(IDLE_SECONDS)),
        )
        await _done(
            *("run", "--detach", "--name", watcher, *label, "--network", f"container:{emulator}", *BOX),
            *("--volume", f"{connection}:/connection:ro"),
            *("--env", f"PULLI_IDLE={IDLE_SECONDS}", "--env", f"PULLI_EMULATOR={json.dumps(AWS_EMULATOR)}"),
            *("--entrypoint", "python", self.sandbox, "/opt/pulli/watching.py"),
        )
        version = await _done("run", "--rm", "--network", "none", self.emulator, "--version")
        return f"AWS Emulator {version.splitlines()[0].removeprefix('Version:').strip()}"

    async def alive(self, watch: str) -> bool:
        found = await _done("ps", "--quiet", "--filter", f"label={LABEL}={watch}")
        return len(found.splitlines()) == 2

    async def tell(self, watch: str, command: Command, given: dict[str, Any], note: Note = silent) -> dict[str, Any]:
        pipe = asyncio.subprocess.PIPE
        process = await asyncio.create_subprocess_exec(
            *("docker", "exec", "--interactive", self._names(watch)[1], "python", "/opt/pulli/ask.py"),
            stdin=pipe,
            stdout=pipe,
            stderr=pipe,
            limit=1 << 25,
        )
        assert process.stdin and process.stdout and process.stderr
        try:
            async with asyncio.timeout(COMMAND_SECONDS):
                process.stdin.write(json.dumps({**given, "command": command}).encode())
                process.stdin.write_eof()
                async for line in process.stdout:
                    item = json.loads(line)
                    if "result" in item:
                        return item["result"]
                    await note(item)
                said = (await process.stderr.read()).decode(errors="replace")
        except TimeoutError as error:
            raise SandboxUnavailable("The emulator took too long") from error
        finally:
            if process.returncode is None:
                process.kill()
            await process.wait()
        raise SandboxUnavailable(said.strip()[-300:] or "The watch stopped before it finished")

    async def end(self, watch: str) -> None:
        emulator, watcher, connection = self._names(watch)
        await docker("rm", "--force", watcher, emulator)
        await docker("volume", "rm", "--force", connection)

    async def sweep(self, keep: Sequence[str]) -> None:
        shape = f'{{{{.Label "{LABEL}"}}}} {{{{.Label "{SINCE}"}}}}'
        found = await _done("volume", "ls", "--filter", f"label={LABEL}", "--format", shape)
        for watch, since in (line.split() for line in found.splitlines()):
            if watch not in keep and int(since) < time.time() - FORGOTTEN_SECONDS:
                await self.end(watch)


class RemoteWatchroom:
    def __init__(self, socket: str) -> None:
        self.socket = socket

    @asynccontextmanager
    async def _client(self) -> AsyncGenerator[httpx.AsyncClient]:
        transport = httpx.AsyncHTTPTransport(uds=self.socket)
        timeout = httpx.Timeout(10, read=COMMAND_SECONDS + 30)
        try:
            async with httpx.AsyncClient(transport=transport, base_url="http://runner", timeout=timeout) as client:
                yield client
        except httpx.HTTPError as error:
            raise SandboxUnavailable("The sandbox runner is not answering") from error

    async def _ask(self, method: str, path: str, body: Any = None) -> Any:
        async with self._client() as client:
            response = await client.request(method, path, json=body)
        said = response.json()
        if response.status_code != 200:
            raise SandboxUnavailable(said.get("message", "The sandbox runner refused a command"))
        return said

    async def begin(self, watch: str) -> str:
        return (await self._ask("POST", f"/watches/{watch}"))["emulator"]

    async def alive(self, watch: str) -> bool:
        return (await self._ask("GET", f"/watches/{watch}"))["alive"]

    async def end(self, watch: str) -> None:
        await self._ask("DELETE", f"/watches/{watch}")

    async def sweep(self, keep: Sequence[str]) -> None:
        await self._ask("POST", "/watches", {"keep": list(keep)})

    async def tell(self, watch: str, command: Command, given: dict[str, Any], note: Note = silent) -> dict[str, Any]:
        async with (
            self._client() as client,
            client.stream("POST", f"/watches/{watch}/{command}", json=given) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                item = json.loads(line)
                if "result" in item:
                    return item["result"]
                if "unavailable" in item:
                    raise SandboxUnavailable(item["unavailable"])
                await note(item)
        raise SandboxUnavailable("The sandbox runner closed the connection before it finished")
