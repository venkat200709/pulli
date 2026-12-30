import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Any

from fastapi import FastAPI, Path, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from pulli.live.emulators import chosen
from pulli.live.watchroom import Command, DockerWatchroom, Note, Watchroom
from pulli.names import RUN_ID
from pulli.sandbox import DockerSandbox, Mode, SandboxTimeout, SandboxUnavailable, Toolbox
from pulli.settings import Settings

log = logging.getLogger("pulli.runner")

MAX_BYTES = 20_000_000
WatchId = Annotated[str, Path(pattern=RUN_ID)]
Work = Callable[[Note], Awaitable[dict[str, Any]]]


class Keep(BaseModel):
    keep: list[str]


def runner(given: Toolbox | None = None, watchroom: Watchroom | None = None) -> FastAPI:
    settings = Settings()
    sandbox = given or DockerSandbox(settings.sandbox_image, settings.sandbox_seconds)
    room = watchroom or DockerWatchroom(settings.sandbox_image, chosen(settings))
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.exception_handler(SandboxTimeout)
    @app.exception_handler(SandboxUnavailable)
    async def unavailable(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"message": str(error)}, 503)

    @app.get("/tools")
    async def tools() -> dict[str, str]:
        return await sandbox.tools()

    @app.post("/run/{mode}")
    async def run(mode: Mode, request: Request) -> Response:
        if int(request.headers.get("content-length", MAX_BYTES + 1)) > MAX_BYTES:
            return JSONResponse({"error": "too large"}, 413)
        given = await request.json()

        async def work(say: Note) -> dict[str, Any]:
            async def on_step(step: str, seconds: float) -> None:
                await say({"step": step, "seconds": seconds})

            return await sandbox.run(mode, given, on_step)

        return StreamingResponse(_lines(work), media_type="application/x-ndjson")

    @app.post("/watches")
    async def sweep(said: Keep) -> dict[str, bool]:
        await room.sweep(said.keep)
        return {"ok": True}

    @app.post("/watches/{watch}")
    async def begin(watch: WatchId) -> dict[str, str]:
        return {"emulator": await room.begin(watch)}

    @app.get("/watches/{watch}")
    async def alive(watch: WatchId) -> dict[str, bool]:
        return {"alive": await room.alive(watch)}

    @app.delete("/watches/{watch}")
    async def end(watch: WatchId) -> dict[str, bool]:
        await room.end(watch)
        return {"ok": True}

    @app.post("/watches/{watch}/{command}")
    async def tell(watch: WatchId, command: Command, request: Request) -> Response:
        if int(request.headers.get("content-length", MAX_BYTES + 1)) > MAX_BYTES:
            return JSONResponse({"error": "too large"}, 413)
        given = await request.json()
        return StreamingResponse(
            _lines(lambda say: room.tell(watch, command, given, say)), media_type="application/x-ndjson"
        )

    return app


async def _outcome(work: Work, say: Note) -> dict[str, Any]:
    try:
        return {"result": await work(say)}
    except SandboxTimeout as error:
        return {"timeout": str(error)}
    except SandboxUnavailable as error:
        return {"unavailable": str(error)}
    except Exception:
        log.exception("a fault in the runner")
        return {"unavailable": "The sandbox runner stopped on a fault of its own"}


async def _lines(work: Work) -> AsyncIterator[str]:
    said: asyncio.Queue[tuple[bool, dict[str, Any]]] = asyncio.Queue()

    async def say(line: dict[str, Any]) -> None:
        await said.put((False, line))

    task = asyncio.create_task(_outcome(work, say))
    task.add_done_callback(lambda done: None if done.cancelled() else said.put_nowait((True, done.result())))
    try:
        while True:
            last, item = await said.get()
            yield json.dumps(item) + "\n"
            if last:
                return
    finally:
        task.cancel()
