import argparse
import asyncio
import json
import statistics
import time
from collections import Counter
from pathlib import Path

import httpx

STEPS, SECONDS = (10, 25, 50, 100, 200, 400), 8
VIEWERS = (50, 100, 200, 400, 800)
SLOW, WRONG = 1.0, 0.01
REQUEST = "A private bucket for app logs, deleted after 90 days"


def client(base: str, many: int) -> httpx.AsyncClient:
    limits = httpx.Limits(max_connections=many + 10, max_keepalive_connections=many + 10)
    return httpx.AsyncClient(base_url=base, timeout=30, limits=limits, trust_env=False)


async def start(web: httpx.AsyncClient) -> str:
    while (answer := await web.post("/api/runs", json={"request": REQUEST})).status_code == 429:
        await asyncio.sleep(2)
    return answer.raise_for_status().json()["id"]


async def ended(web: httpx.AsyncClient, run: str) -> list[dict[str, object]]:
    seen: list[dict[str, object]] = []
    async with web.stream("GET", f"/api/runs/{run}/stream") as lines:
        async for line in lines.aiter_lines():
            if line.startswith('data: {"'):
                seen.append(json.loads(line[6:]))
                if '"run.failed"' in line:
                    break
    return seen


async def visits(base: str, paths: list[str], many: int) -> tuple[list[float], Counter[str]]:
    took: list[float] = []
    said = Counter[str]()
    until = time.monotonic() + SECONDS

    async def visitor(web: httpx.AsyncClient, at: int) -> None:
        while (began := time.monotonic()) < until:
            try:
                status = str((await web.get(paths[at % len(paths)])).status_code)
            except httpx.HTTPError as error:
                status = type(error).__name__
            took.append(time.monotonic() - began)
            said[status] += 1
            at += 1

    async with client(base, many) as web:
        await asyncio.gather(*(visitor(web, at) for at in range(many)))
    return took, said


async def reads(base: str, paths: list[str]) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for many in STEPS:
        took, said = await visits(base, paths, many)
        cuts = statistics.quantiles(took, n=100)
        wrong = 1 - said["200"] / len(took)
        line = {"at_once": many, "answers_per_second": round(len(took) / SECONDS), "wrong": round(wrong, 4)}
        found.append(line | {"median_ms": round(cuts[49] * 1000), "p95_ms": round(cuts[94] * 1000), "said": said})
        print(found[-1], flush=True)
        if wrong > WRONG or cuts[94] > SLOW:
            break
    return found


async def viewers(base: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for many in VIEWERS:
        async with client(base, many) as web:
            run, began = await start(web), time.monotonic()
            seen = await asyncio.gather(*(ended(web, run) for _ in range(many)), return_exceptions=True)
        logs = [len(item) for item in seen if isinstance(item, list)]
        whole = sum(length == max(logs) for length in logs)
        broke = Counter(type(item).__name__ for item in seen if isinstance(item, BaseException))
        line = {"viewers": many, "saw_the_whole_run": whole, "events_each": max(logs, default=0)}
        found.append(line | {"seconds": round(time.monotonic() - began, 1), "broke": broke})
        print(found[-1], flush=True)
        if whole < many:
            break
    return found


async def work(base: str, many: int) -> dict[str, object]:
    async with client(base, many) as web:
        began = time.monotonic()
        runs = [await start(web) for _ in range(many)]
        ends = await asyncio.gather(*(ended(web, run) for run in runs))
        seconds = time.monotonic() - began
    last = Counter(str(events[-1]["payload"]["type"]) for events in ends)
    return {"runs": many, "seconds": round(seconds, 1), "runs_per_hour": round(many * 3600 / seconds), "ends": last}


async def main() -> None:
    given = argparse.ArgumentParser()
    given.add_argument("base")
    given.add_argument("to", type=Path)
    given.add_argument("--runs", type=int, default=30)
    said = given.parse_args()
    async with client(said.base, 5) as web:
        run = await start(web)
        await ended(web, run)
    api = ["/api/runs", f"/api/runs/{run}/log", "/api/stacks", "/api/status", "/api/library"]
    pages = [f"/runs/{run}", "/runs", "/live", "/status"]
    found = {
        "api": await reads(said.base, api),
        "pages": await reads(said.base, pages),
        "viewers": await viewers(said.base),
        "work": await work(said.base, said.runs),
    }
    said.to.write_text(json.dumps(found, indent=2) + "\n")
    print(json.dumps(found["work"]))


if __name__ == "__main__":
    asyncio.run(main())
