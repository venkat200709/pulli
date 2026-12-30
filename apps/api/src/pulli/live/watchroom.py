import asyncio
import json
import re
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any, Literal, Protocol

import httpx

from pulli.live.emulators import IDLE_SECONDS, Emulator, Place, done
from pulli.sandbox import BOX, SandboxUnavailable, docker

Command = Literal["deploy", "look", "make_public"]
Note = Callable[[dict[str, Any]], Awaitable[None]]

COMMAND_SECONDS = 420
FORGOTTEN_SECONDS = IDLE_SECONDS + 300
LABEL, SINCE = "pulli.watch", "pulli.since"
NAME = re.compile(r"[a-z2-9]{4}-[a-z2-9]{4}")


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


class DockerWatchroom:
    def __init__(self, sandbox: str, emulator: Emulator) -> None:
        self.sandbox = sandbox
        self.emulator = emulator

    def _place(self, watch: str) -> Place:
        if not NAME.fullmatch(watch):
            raise ValueError("not a watch")
        return Place(
            watch=watch,
            emulator=f"pulli-emulator-{watch}",
            watcher=f"pulli-watch-{watch}",
            shared=f"pulli-connection-{watch}",
            label=("--label", f"{LABEL}={watch}"),
        )

    async def begin(self, watch: str) -> str:
        place = self._place(watch)
        await self.end(watch)
        await done("volume", "create", *place.label, "--label", f"{SINCE}={int(time.time())}", place.shared)
        joined = await self.emulator.start(place)
        await done(
            *("run", "--detach", "--name", place.watcher, *place.label, *joined, *BOX),
            *("--env", f"PULLI_IDLE={IDLE_SECONDS}", "--env", f"PULLI_EMULATOR={json.dumps(self.emulator.reach)}"),
            *("--entrypoint", "python", self.sandbox, "/opt/pulli/watching.py"),
        )
        return f"{self.emulator.name} {await self.emulator.version()}"

    async def alive(self, watch: str) -> bool:
        found = await done("ps", "--quiet", "--filter", f"label={LABEL}={watch}")
        return len(found.splitlines()) == 2

    async def tell(self, watch: str, command: Command, given: dict[str, Any], note: Note = silent) -> dict[str, Any]:
        pipe = asyncio.subprocess.PIPE
        process = await asyncio.create_subprocess_exec(
            *("docker", "exec", "--interactive", self._place(watch).watcher, "python", "/opt/pulli/ask.py"),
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
        if not await self.alive(watch):
            raise SandboxUnavailable(self.emulator.gone)
        raise SandboxUnavailable(said.strip()[-300:] or "The watch stopped before it finished")

    async def end(self, watch: str) -> None:
        place = self._place(watch)
        await docker("rm", "--force", place.watcher, place.emulator)
        await docker("network", "rm", "--force", place.shared)
        await docker("volume", "rm", "--force", place.shared)

    async def sweep(self, keep: Sequence[str]) -> None:
        shape = f'{{{{.Label "{LABEL}"}}}} {{{{.Label "{SINCE}"}}}}'
        found = await done("volume", "ls", "--filter", f"label={LABEL}", "--format", shape)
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
