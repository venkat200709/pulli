import gzip
import hashlib
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Protocol

import yaml

from pulli import events as ev
from pulli.shapes import Frozen
from pulli.state import RunState, fold


class Source(Protocol):
    async def events(self, run: str, after: int = 0) -> list[ev.Event]: ...

    async def fetch(self, run: str, digest: str) -> bytes | None: ...


class Recording(Frozen):
    id: str
    shows: str


class Recorded(Frozen):
    id: str
    shows: str
    state: RunState
    model: str
    started: datetime
    seconds: int


def _files(events: Iterable[ev.Event]) -> set[str]:
    found: set[str | None] = set()
    for payload in (event.payload for event in events):
        match payload:
            case ev.CodeValidated(plan=plan):
                found.add(plan)
            case ev.ProofBuilt(bundle=bundle, report=report):
                found |= {bundle, report}
            case _:
                pass
    return {digest for digest in found if digest}


async def record(home: Path, source: Source, run: str) -> int:
    events = await source.events(run)
    if not events or not isinstance(events[-1].payload, ev.RunFinished):
        raise ValueError(f"{run} is not a finished run")
    place = home / run
    place.mkdir(parents=True, exist_ok=True)
    (place / "events.jsonl").write_text("".join(event.model_dump_json() + "\n" for event in events))
    wanted = _files(events)
    for digest in wanted:
        body = await source.fetch(run, digest)
        if body is None:
            raise ValueError(f"{run} has lost {digest}")
        (place / f"{digest}.gz").write_bytes(gzip.compress(body, mtime=0))
    return len(wanted)


def _recorded(chosen: Recording, events: list[ev.Event]) -> Recorded:
    state = fold(chosen.id, (event.payload for event in events))
    began = next(event.at for event in events if isinstance(event.payload, ev.StageStarted))
    assert state.recipe is not None and state.outcome is not None
    return Recorded(
        id=chosen.id,
        shows=chosen.shows,
        state=state,
        model=state.recipe.model,
        started=began,
        seconds=round((events[-1].at - began).total_seconds()),
    )


class Shelf:
    def __init__(self, home: Path) -> None:
        self.home = home
        listed = home / "runs.yaml"
        chosen = [Recording.model_validate(item) for item in yaml.safe_load(listed.read_text())]
        self._events = {item.id: self._read(item.id) for item in chosen}
        self.runs = [_recorded(item, self._events[item.id]) for item in chosen]

    def _read(self, run: str) -> list[ev.Event]:
        lines = (self.home / run / "events.jsonl").read_text().splitlines()
        return [ev.Event.model_validate_json(line) for line in lines]

    async def events(self, run: str, after: int = 0) -> list[ev.Event]:
        return [event for event in self._events.get(run, []) if event.seq > after]

    async def fetch(self, run: str, digest: str) -> bytes | None:
        path = self.home / run / f"{digest}.gz"
        if run not in self._events or not path.is_file():
            return None
        body = gzip.decompress(path.read_bytes())
        return body if hashlib.sha256(body).hexdigest() == digest else None
