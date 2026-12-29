import hashlib
from datetime import UTC, datetime
from typing import Protocol

from pulli.events import Event, Payload


class Journal(Protocol):
    run: str

    async def events(self) -> list[Event]: ...

    async def append(self, payload: Payload) -> Event: ...

    async def keep(self, body: bytes) -> str: ...

    async def fetch(self, digest: str) -> bytes: ...


class MemoryJournal:
    def __init__(self, run: str) -> None:
        self.run = run
        self._events: list[Event] = []
        self._blobs: dict[str, bytes] = {}

    async def events(self) -> list[Event]:
        return list(self._events)

    async def append(self, payload: Payload) -> Event:
        event = Event(run=self.run, seq=len(self._events) + 1, at=datetime.now(UTC), payload=payload)
        self._events.append(event)
        return event

    async def keep(self, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()
        self._blobs[digest] = body
        return digest

    async def fetch(self, digest: str) -> bytes:
        return self._blobs[digest]
