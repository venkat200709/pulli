import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from pulli.library import Library
from pulli.live.gates import Gates
from pulli.live.matching import About, Subject, why
from pulli.live.rows import SignalRow, SourceRow, StackRow
from pulli.live.sources import Item, Source, Unreadable, safe
from pulli.live.stacks import Facts, Stacks
from pulli.live.summary import summarise
from pulli.models.base import Model, ModelUnavailable
from pulli.shapes import Frozen
from pulli.store import Store

log = logging.getLogger("pulli.news")

AGENT = "pulli"
TIMEOUT = httpx.Timeout(10, read=20)
WHOLE_SECONDS = 45
FIRST_RETRY = 60
SHOWN = 60
SUMMARY_TRIES = 3


class SourceDown(Exception):
    pass


@dataclass(frozen=True)
class Answer:
    items: list[Item] | None
    marks: dict[str, str] = field(default_factory=dict[str, str])


class Touch(Frozen):
    stack: str
    why: str


def subject(library: Library, row: StackRow) -> Subject:
    facts = Facts.model_validate(row.facts, extra="ignore")
    numbers = {
        library.controls[name].numbers.get(row.benchmark, "") for name in facts.controls if name in library.controls
    }
    return Subject(
        facts=facts,
        tools=row.tools,
        benchmark=row.benchmark,
        numbers=tuple(sorted(numbers - {""})),
        repository=row.repository,
        folder=row.folder,
    )


def touched(library: Library, about: About, rows: Sequence[StackRow]) -> list[Touch]:
    found = ((row.id, why(about, subject(library, row))) for row in rows)
    return [Touch(stack=stack, why=said) for stack, said in found if said]


def pause(source: Source, failures: int) -> timedelta:
    return timedelta(seconds=min(FIRST_RETRY * 2 ** max(failures - 1, 0), max(source.every, FIRST_RETRY)))


async def fetch(client: httpx.AsyncClient, source: Source, marks: dict[str, Any], library: Library) -> Answer:
    headers = {"User-Agent": AGENT, **source.headers}
    headers |= {
        name: marks[mark]
        for name, mark in (("If-None-Match", "etag"), ("If-Modified-Since", "modified"))
        if marks.get(mark)
    }
    try:
        async with asyncio.timeout(WHOLE_SECONDS), client.stream("GET", source.url, headers=headers) as response:
            if response.status_code == 304:
                return Answer(items=None, marks=dict(marks))
            if response.status_code != 200:
                raise SourceDown(f"It answered with status {response.status_code}")
            body = bytearray()
            async for piece in response.aiter_bytes():
                body += piece
                if len(body) > source.most:
                    raise SourceDown("It sent more than Pulli reads")
    except (httpx.HTTPError, TimeoutError) as error:
        raise SourceDown("It did not answer") from error
    try:
        items = await asyncio.to_thread(source.read, bytes(body), library)
    except Unreadable as error:
        raise SourceDown(str(error)) from error
    kept = {"etag": response.headers.get("etag"), "modified": response.headers.get("last-modified")}
    return Answer(items=items, marks={name: value for name, value in kept.items() if value})


async def answers(model: Model) -> bool:
    try:
        await model.info()
    except ModelUnavailable:
        return False
    return True


class News:
    def __init__(
        self,
        store: Store,
        library: Library,
        sources: Sequence[Source],
        gates: Gates | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.store = store
        self.library = library
        self.sources = {source.name: source for source in sources}
        self.gates = gates
        self.transport = transport

    async def every(self, workspace: str | None = None) -> dict[str, Source]:
        gates = await self.gates.sources(workspace) if self.gates else []
        return {**self.sources, **{source.name: source for source in gates}}

    async def known(self, names: Collection[str] | None = None) -> dict[str, SourceRow]:
        wanted = self.sources if names is None else names
        async with self.store.session.begin() as session:
            for name in self.sources:
                await session.execute(insert(SourceRow).values(name=name, marks={}).on_conflict_do_nothing())
            rows = await session.scalars(select(SourceRow).where(SourceRow.name.in_(wanted)))
            return {row.name: row for row in rows}

    async def due(self, names: Collection[str]) -> list[SourceRow]:
        await self.known()
        async with self.store.session() as session:
            query = select(SourceRow).where(SourceRow.name.in_(names), SourceRow.next_at <= func.now())
            return list(await session.scalars(query))

    async def _worked(self, source: Source, answer: Answer) -> None:
        async with self.store.session.begin() as session:
            if source.standing and answer.items is not None:
                past = SignalRow.key.not_in([item.key for item in answer.items])
                await session.execute(delete(SignalRow).where(SignalRow.source == source.name, past))
            for item in answer.items or ():
                row = {
                    "source": source.name,
                    "key": item.key,
                    "title": item.title,
                    "link": safe(item.link, source.links, source.page),
                    "facts": item.about.model_dump(mode="json"),
                    "published_at": item.published_at,
                }
                await session.execute(insert(SignalRow).values(row).on_conflict_do_nothing())
            await session.execute(
                update(SourceRow)
                .where(SourceRow.name == source.name)
                .values(
                    marks=answer.marks,
                    trouble=None,
                    failures=0,
                    checked_at=func.now(),
                    worked_at=func.now(),
                    next_at=func.now() + timedelta(seconds=source.every),
                )
            )

    async def _failed(self, source: Source, failures: int, trouble: str) -> None:
        async with self.store.session.begin() as session:
            await session.execute(
                update(SourceRow)
                .where(SourceRow.name == source.name)
                .values(
                    trouble=trouble,
                    failures=failures,
                    checked_at=func.now(),
                    next_at=func.now() + pause(source, failures),
                )
            )

    async def visit(self, source: Source, row: SourceRow, afresh: bool = False) -> list[Item]:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False, transport=self.transport) as client:
                answer = await fetch(client, source, {} if afresh else row.marks, self.library)
        except SourceDown as error:
            log.warning("a source is down", extra={"fields": {"source": row.name, "trouble": str(error)}})
            await self._failed(source, row.failures + 1, str(error))
            return []
        await self._worked(source, answer)
        return answer.items or []

    async def signals(self, names: Collection[str] | None = None, limit: int = SHOWN) -> list[SignalRow]:
        when = func.coalesce(SignalRow.published_at, SignalRow.found_at)
        async with self.store.session() as session:
            wanted = SignalRow.source.in_(self.sources if names is None else names)
            query = select(SignalRow).where(wanted).order_by(when.desc(), SignalRow.id)
            return list(await session.scalars(query.limit(limit)))

    async def unsummed(self, stacks: Stacks) -> list[tuple[SignalRow, tuple[str, ...]]]:
        rows = await stacks.all()
        kinds = {kind for row in rows for kind in Facts.model_validate(row.facts, extra="ignore").kinds}
        found: list[tuple[SignalRow, tuple[str, ...]]] = []
        for signal in await self.signals():
            about = About.model_validate(signal.facts, extra="ignore")
            told = about.tool != "checkov" and not about.benchmark
            open_ = signal.summary is None and signal.summary_tries < SUMMARY_TRIES
            if told and open_ and touched(self.library, about, rows):
                found.append((signal, tuple(kind for kind in about.kinds if kind in kinds) if about.tool else ()))
        return found

    async def round(self, stacks: Stacks, model: Model) -> None:
        read: dict[str, list[Item]] = {}
        asked = await self.every() if self.gates and self.gates.hearing == "asks" else self.sources
        for row in await self.due(asked):
            read[row.name] = await self.visit(asked[row.name], row)
        wanting = await self.unsummed(stacks)
        if not wanting or not await answers(model):
            return
        known = await self.known()
        for name in {signal.source for signal, _ in wanting if not read.get(signal.source)}:
            if not known[name].failures:
                read[name] = await self.visit(self.sources[name], known[name], afresh=True)
        for signal, kinds in wanting:
            item = next((item for item in read.get(signal.source, []) if item.key == signal.key), None)
            try:
                said = await summarise(model, item, kinds) if item else None
            except ModelUnavailable:
                return
            async with self.store.session.begin() as session:
                kept = await session.get_one(SignalRow, signal.id)
                kept.summary_tries += 1
                if said:
                    kept.summary, kept.summary_by = said


def newest_only(signals: Sequence[SignalRow]) -> list[SignalRow]:
    seen: set[str] = set()
    kept: list[SignalRow] = []
    for signal in signals:
        about = About.model_validate(signal.facts, extra="ignore")
        group = signal.source if about.tool else ""
        if not group or group not in seen:
            kept.append(signal)
        seen.add(group)
    return kept


def when(signal: SignalRow) -> datetime:
    return signal.published_at or signal.found_at
