import asyncio
import gzip
import hashlib
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pulli import events as ev
from pulli.benchmark.answers import AnsweredModel, NotAnswered
from pulli.benchmark.cases import Case
from pulli.benchmark.judge import Judge, Verdict
from pulli.events import Event, Payload
from pulli.pipeline import Pipeline, Tools
from pulli.prompting import ask, prompt, quoted
from pulli.sandbox import Mode, OnStep, Sandbox
from pulli.shapes import Frozen
from pulli.stages.write import generation_prompt
from pulli.state import Round, RunState, next_step

Arm = Literal["plain", "told", "retrieved", "repaired"]
ARMS: tuple[Arm, ...] = ("plain", "told", "retrieved", "repaired")
SOURCE = "main.tf"


class Turn(Frozen):
    number: int
    code: str
    valid: bool
    open: int | None
    lost: int | None
    problems: tuple[str, ...] = ()
    accepted: bool | None = None
    rules: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


class Attempt(Frozen):
    run: str
    case: str
    group: str
    service: str
    arm: Arm
    repeat: int
    model: str
    digest: str | None
    verdict: Verdict
    code: str
    prompt_tokens: int
    output_tokens: int
    model_seconds: float
    check_seconds: float
    cut_off: bool
    answers: tuple[str, ...]
    refused: str | None = None
    turns: tuple[Turn, ...] = ()

    @property
    def passed(self) -> bool:
        return self.verdict.passed


class StoredSandbox:
    def __init__(self, inner: Sandbox, home: Path) -> None:
        self.inner = inner
        self.home = home
        home.mkdir(parents=True, exist_ok=True)

    async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
        name = hashlib.sha256(json.dumps([mode, given], sort_keys=True).encode()).hexdigest()[:24]
        path = self.home / f"{name}.json.gz"
        if not path.exists():
            result = await self.inner.run(mode, given, on_step)
            path.write_bytes(gzip.compress(json.dumps(result).encode()))
            return result
        return json.loads(gzip.decompress(path.read_bytes()))


class FileJournal:
    def __init__(self, home: Path, run: str) -> None:
        self.run = run
        self.path = home / "journals" / f"{run}.jsonl"
        self.blobs = home / "blobs"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.blobs.mkdir(parents=True, exist_ok=True)
        lines = self.path.read_text().splitlines() if self.path.exists() else []
        self._events = [Event.model_validate_json(line) for line in lines]

    async def events(self) -> list[Event]:
        return list(self._events)

    async def append(self, payload: Payload) -> Event:
        event = Event(run=self.run, seq=len(self._events) + 1, at=datetime.now(UTC), payload=payload)
        self._events.append(event)
        with self.path.open("a") as out:
            out.write(event.model_dump_json() + "\n")
        return event

    async def keep(self, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()
        (self.blobs / f"{digest}.gz").write_bytes(gzip.compress(body))
        return digest

    async def fetch(self, digest: str) -> bytes:
        return gzip.decompress((self.blobs / f"{digest}.gz").read_bytes())


def _seconds(events: Sequence[Event], stages: set[str], rounds: int) -> float:
    done = [event.payload for event in events if isinstance(event.payload, ev.StageFinished)]
    return round(sum(item.seconds for item in done if item.stage in stages and item.round < rounds), 1)


def _uses(events: Sequence[Event], rounds: int) -> list[ev.ModelUse]:
    found: list[ev.ModelUse] = []
    for payload in (event.payload for event in events):
        if isinstance(payload, ev.IntentRead | ev.IntentAsked | ev.IntentOutside) and payload.use:
            found.append(payload.use)
        if isinstance(payload, ev.CodeWritten) and payload.round < rounds:
            found.append(payload.use)
    return found


def _turn(item: Round) -> Turn:
    return Turn(
        number=item.number,
        code=item.code or "",
        valid=item.judged is not None,
        open=len(item.judged.open_dots) if item.judged else None,
        lost=len(item.judged.losses) if item.judged else None,
        problems=tuple(f"{problem.stage}: {problem.summary}" for problem in item.problems),
        accepted=item.accepted,
        rules=tuple(reason.rule for reason in item.reasons),
        reasons=tuple(reason.message for reason in item.reasons),
    )


class Bench:
    def __init__(self, tools: Tools, judge: Judge, model: AnsweredModel, home: Path, benchmark: str) -> None:
        self.tools = tools
        self.judge = judge
        self.model = model
        self.home = home
        self.benchmark = benchmark

    def _seeded(self, repeat: int) -> AnsweredModel:
        return AnsweredModel(
            self.model.answers, self.model.host.model, repeat, self.model.extra.items(), self.model.hosted
        )

    async def alone(self, case: Case, arm: Arm, repeat: int) -> Attempt | None:
        model = self._seeded(repeat)
        given = prompt(arm, f"<request>\n{quoted(case.request)}\n</request>")
        try:
            finished, use = await ask(model, given)
        except NotAnswered:
            return None
        verdict = await self.judge.judge(case, finished.text)
        return Attempt(
            run=f"{case.id}-{repeat}-{arm}",
            case=case.id,
            group=case.group,
            service=case.service,
            arm=arm,
            repeat=repeat,
            model=use.model,
            digest=use.digest,
            verdict=verdict,
            code=finished.text,
            prompt_tokens=use.prompt_tokens,
            output_tokens=use.output_tokens,
            model_seconds=use.seconds,
            check_seconds=0,
            cut_off=finished.cut_off,
            answers=tuple(model.used),
        )

    def _ask_ahead(self, model: AnsweredModel, state: RunState) -> None:
        if state.intent and next_step(state) == "write" and (not state.rounds or state.last.number == 0):
            for part in state.intent.resources:
                if not state.intent.was_added(part):
                    model.prepare(generation_prompt(self.tools.library, state, part))

    async def _pipeline(self, case: Case, repeat: int) -> tuple[FileJournal, RunState, AnsweredModel] | None:
        journal = FileJournal(self.home, f"{case.id}-{repeat}")
        if not await journal.events():
            await journal.append(ev.RunCreated(request=case.request, benchmark=self.benchmark))
        model = self._seeded(repeat)
        tools = replace(self.tools, model=model)
        while True:
            pipeline = Pipeline(tools, journal)
            try:
                state = await pipeline.run()
            except NotAnswered:
                self._ask_ahead(model, pipeline.state)
                return None
            finally:
                self._remember(journal.run, model.used)
            if not state.question:
                return journal, state, model
            choice = "public" if case.files_for_everyone else "private"
            await journal.append(ev.IntentAnswered(question=state.question.id, choice=choice))

    async def _verdict(self, case: Case, journal: FileJournal, item: Round) -> Verdict:
        if item.plan and item.findings and item.code:
            plan = json.loads(await journal.fetch(item.plan))
            findings = json.loads(await journal.fetch(item.findings))["findings"]
            on_plan = [found for found in findings if found.get("file") != SOURCE]
            on_source = [found for found in findings if found.get("file") == SOURCE]
            return await self.judge.judged(case, item.code, plan, on_plan, on_source)
        return await self.judge.judge(case, item.code or "")

    async def with_pulli(self, case: Case, repeat: int) -> list[Attempt] | None:
        done = await self._pipeline(case, repeat)
        if done is None:
            return None
        journal, state, model = done
        events = await journal.events()
        refused = state.outside.message if state.outside else state.failed.message if state.failed else None
        chosen: dict[Arm, tuple[Round | None, int]] = {
            "retrieved": (state.rounds[0] if state.rounds else None, 1),
            "repaired": (state.standing if state.rounds else None, len(state.rounds) or 1),
        }
        info = await model.info()
        records: list[Attempt] = []
        for arm, (item, rounds) in chosen.items():
            uses = _uses(events, rounds)
            nothing = Verdict(valid=False, why="no_code", says=refused or "")
            records.append(
                Attempt(
                    run=f"{case.id}-{repeat}-{arm}",
                    case=case.id,
                    group=case.group,
                    service=case.service,
                    arm=arm,
                    repeat=repeat,
                    model=info.name,
                    digest=info.digest,
                    verdict=await self._verdict(case, journal, item) if item else nothing,
                    code=(item.code or "") if item else "",
                    prompt_tokens=sum(use.prompt_tokens for use in uses),
                    output_tokens=sum(use.output_tokens for use in uses),
                    model_seconds=round(sum(use.seconds for use in uses), 2),
                    check_seconds=_seconds(events, {"validate", "check"}, rounds),
                    cut_off=False,
                    answers=tuple(self._used(journal.run)),
                    refused=refused,
                    turns=tuple(map(_turn, state.rounds[:rounds])),
                )
            )
        return records

    def _used(self, run: str) -> list[str]:
        path = self.home / "used" / f"{run}.json"
        return json.loads(path.read_text()) if path.exists() else []

    def _remember(self, run: str, used: Sequence[str]) -> None:
        path = self.home / "used" / f"{run}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(list(dict.fromkeys([*self._used(run), *used]))))

    def _path(self, case: Case, repeat: int, arm: Arm) -> Path:
        return self.home / "records" / f"{case.id}-{repeat}-{arm}.json"

    async def work(self, case: Case, repeat: int, limit: asyncio.Semaphore, only: str | None = None) -> int:
        (self.home / "records").mkdir(parents=True, exist_ok=True)
        waiting = 0
        for arm in ("plain", "told"):
            if only == "pulli" or self._path(case, repeat, arm).exists():
                continue
            async with limit:
                record = await self.alone(case, arm, repeat)
            waiting += self._write(case, repeat, [record] if record else None)
        if only != "alone" and not self._path(case, repeat, "repaired").exists():
            async with limit:
                records = await self.with_pulli(case, repeat)
            waiting += self._write(case, repeat, records)
        return waiting

    def _write(self, case: Case, repeat: int, records: Sequence[Attempt] | None) -> int:
        for record in records or ():
            self._path(case, repeat, record.arm).write_text(record.model_dump_json(indent=1) + "\n")
        return 0 if records else 1
