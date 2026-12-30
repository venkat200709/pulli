import asyncio
import json
import os
import random
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

from tests.recorded.again import REQUESTS
from tests.recorded.ollama import serve

from pulli import events as ev
from pulli.migrate import migrate
from pulli.queue import enqueue, queue
from pulli.settings import Settings
from pulli.store import Store

RUNS, WORKERS, PLACES = 120, 2, 2
SEED, KILL_EVERY = 7, (20.0, 40.0)
LONGEST = 1800


def begin(*words: str, **given: str) -> subprocess.Popen[bytes]:
    asked = [sys.executable, "-m", *words]
    return subprocess.Popen(asked, env=os.environ | given, stdout=subprocess.DEVNULL, start_new_session=True)


def worker(port: int, socket: str) -> subprocess.Popen[bytes]:
    return begin(
        "pulli.worker",
        PULLI_OLLAMA_URL=f"http://127.0.0.1:{port}",
        PULLI_RUNNER_SOCKET=socket,
        PULLI_WORKER_RUNS=str(PLACES),
        PULLI_NEWS="false",
    )


def read(events: list[ev.Event]) -> dict[str, object]:
    begun, ended, again, waits = Counter[str](), Counter[str](), 0, []
    left: dict[str, float] = {}
    for event in events:
        said = event.payload
        if isinstance(said, ev.StageStarted):
            name = f"{said.stage} {said.round}"
            if name in left:
                again += 1
                waits.append(event.at.timestamp() - left[name])
            begun[name] += 1
            left[name] = event.at.timestamp()
        elif isinstance(said, ev.StageFinished):
            ended[f"{said.stage} {said.round}"] += 1
            left.pop(f"{said.stage} {said.round}", None)
    last = events[-1].payload
    return {
        "end": last.type,
        "again": again,
        "waits": waits,
        "repeated": sum(many - 1 for many in ended.values()),
    }


async def main(to: Path) -> None:
    settings, dice = Settings(), random.Random(SEED)
    migrate(settings.database_url)
    store, app = Store(settings.database_url), queue(settings.psycopg_url)
    server = serve(0, None, 0.01)
    server.handle_error = lambda *_: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    socket = f"{tempfile.mkdtemp()}/runner.sock"
    runner = begin("uvicorn", "pulli.runner:runner", "--factory", "--uds", socket, "--log-level", "warning")
    began, kills = time.monotonic(), 0
    async with app.open_async():
        runs = []
        for number in range(RUNS):
            request = REQUESTS[number % len(REQUESTS)]
            runs.append(await store.create(ev.RunCreated(request=request, benchmark="cis-aws-7.1.0")))
            await enqueue(app, runs[-1])
        workers = [worker(server.server_port, socket) for _ in range(WORKERS)]
        left = RUNS
        while left and time.monotonic() - began < LONGEST:
            await asyncio.sleep(dice.uniform(*KILL_EVERY))
            rows = [await store.run(run) for run in runs]
            left = sum(row is not None and row.status == "running" for row in rows)
            if left > PLACES:
                chosen = dice.randrange(WORKERS)
                os.killpg(workers[chosen].pid, signal.SIGKILL)
                workers[chosen].wait()
                workers[chosen] = worker(server.server_port, socket)
                kills += 1
            print(f"{time.monotonic() - began:5.0f} s  {left} left, {kills} kills", flush=True)
        for one in (*workers, runner):
            one.terminate()
    found = [read(await store.events(run)) for run in runs]
    waits = sorted(wait for item in found for wait in item["waits"])
    said = {
        "runs": RUNS,
        "workers_killed": kills,
        "minutes": round((time.monotonic() - began) / 60, 1),
        "ends": dict(Counter(str(item["end"]) for item in found)),
        "reached_an_end": round(1 - left / RUNS, 4),
        "runs_interrupted_in_a_stage": sum(item["again"] > 0 for item in found),
        "stages_interrupted": sum(item["again"] for item in found),
        "finished_stages_repeated": sum(item["repeated"] for item in found),
        "seconds_until_it_went_on": {"median": statistics.median(waits), "most": waits[-1]} if waits else {},
    }
    to.write_text(json.dumps(said, indent=2) + "\n")
    print(json.dumps(said, indent=2))
    await store.close()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
