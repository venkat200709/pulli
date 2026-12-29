import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from pulli.sandbox import DockerSandbox, Mode, OnStep, Sandbox, SandboxTimeout, SandboxUnavailable
from pulli.settings import Settings

MAX_BYTES = 20_000_000


def runner(given: Sandbox | None = None) -> FastAPI:
    settings = Settings()
    sandbox = given or DockerSandbox(settings.sandbox_image, settings.sandbox_seconds)
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/run/{mode}")
    async def run(mode: Mode, request: Request) -> Response:
        if int(request.headers.get("content-length", MAX_BYTES + 1)) > MAX_BYTES:
            return JSONResponse({"error": "too large"}, 413)
        given = await request.json()
        return StreamingResponse(_lines(sandbox, mode, given), media_type="application/x-ndjson")

    return app


async def _outcome(sandbox: Sandbox, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
    try:
        return {"result": await sandbox.run(mode, given, on_step)}
    except SandboxTimeout as error:
        return {"timeout": str(error)}
    except SandboxUnavailable as error:
        return {"unavailable": str(error)}


async def _lines(sandbox: Sandbox, mode: Mode, given: dict[str, Any]) -> AsyncIterator[str]:
    said: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def note(step: str, seconds: float) -> None:
        await said.put({"step": step, "seconds": seconds})

    work = asyncio.create_task(_outcome(sandbox, mode, given, note))
    work.add_done_callback(lambda done: None if done.cancelled() else said.put_nowait(done.result()))
    try:
        while True:
            item = await said.get()
            yield json.dumps(item) + "\n"
            if "step" not in item:
                return
    finally:
        work.cancel()


class RemoteSandbox:
    def __init__(self, socket: str, seconds: int) -> None:
        self.socket = socket
        self.seconds = seconds

    @asynccontextmanager
    async def _client(self) -> AsyncGenerator[httpx.AsyncClient]:
        transport = httpx.AsyncHTTPTransport(uds=self.socket)
        timeout = httpx.Timeout(10, read=self.seconds + 30)
        async with httpx.AsyncClient(transport=transport, base_url="http://runner", timeout=timeout) as client:
            yield client

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        try:
            async with self._client() as client, client.stream("POST", f"/run/{mode}", json=given) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    item = json.loads(line)
                    if "step" in item:
                        await on_step(item["step"], item["seconds"])
                    elif "timeout" in item:
                        raise SandboxTimeout(item["timeout"])
                    elif "unavailable" in item:
                        raise SandboxUnavailable(item["unavailable"])
                    else:
                        return item["result"]
        except httpx.HTTPError as error:
            raise SandboxUnavailable("The sandbox runner is not answering") from error
        raise SandboxUnavailable("The sandbox runner closed the connection before it finished")
