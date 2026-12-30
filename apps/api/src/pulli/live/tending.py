import asyncio
import logging
import time
from typing import Any

from pulli.live.emulation import adjusted
from pulli.live.events import (
    BucketOpened,
    Change,
    LeftOut,
    PartReady,
    PutBack,
    StackChecked,
    WatchAsked,
    WatchChanged,
    WatchDeployed,
    WatchDeploying,
    WatchStarted,
    WishRefused,
)
from pulli.live.rows import StackRow
from pulli.live.stacks import Stacks
from pulli.live.watches import Watches, pending
from pulli.live.watchroom import Command, Watchroom
from pulli.modules import apart
from pulli.plan import managed
from pulli.repair_rule import Judged
from pulli.sandbox import SandboxUnavailable
from pulli.stages.check import assess
from pulli.state import RunState

log = logging.getLogger("pulli.watch")

POLL_SECONDS = 0.5
FAILURES = 3
THE_REST = "The whole stack"


class Gone(Exception):
    pass


class Refused(Exception):
    pass


class Tending:
    def __init__(self, stacks: Stacks, watches: Watches, room: Watchroom, look_seconds: float) -> None:
        self.stacks = stacks
        self.watches = watches
        self.room = room
        self.look_seconds = look_seconds

    async def run(self, watch: str) -> None:
        row = await self.watches.get(watch)
        if row is None or row.ended_at:
            await self.room.end(watch)
            return
        stack = await self.stacks.get(row.stack)
        if stack is None:
            await self._close(watch, "The stack was removed")
            return
        state, last = await self.stacks.run_of(stack.run), await self.stacks.last_checked(stack.id)
        try:
            await One(self, watch, stack, state, last).tend()
        except Gone as error:
            await self._close(watch, str(error))
        except (SandboxUnavailable, Refused) as error:
            await self._close(watch, str(error), failed=True)
        except Exception:
            log.exception("a watch stopped")
            await self._close(watch, "Something went wrong inside Pulli", failed=True)

    async def _close(self, watch: str, because: str, failed: bool = False) -> None:
        await self.watches.end(watch, because, failed)
        try:
            await self.room.end(watch)
        except SandboxUnavailable:
            log.warning("a watch is left to the next sweep")


class One:
    def __init__(self, desk: Tending, watch: str, stack: StackRow, state: RunState, last: StackChecked) -> None:
        assert state.intent
        self.watches, self.room, self.look_seconds = desk.watches, desk.room, desk.look_seconds
        self.library = desk.stacks.library
        self.watch, self.stack, self.last = watch, stack, last
        self.intent, self.known, self.code = state.intent, state.baseline, state.standing.code or ""
        self.base: WatchDeployed | None = None
        self.failures = 0

    async def tend(self) -> None:
        events = await self.watches.log(self.watch)
        found = [event.payload for event in events if isinstance(event.payload, WatchDeployed)]
        if found and await self.room.alive(self.watch):
            self.base = found[-1]
        else:
            await self._deploy()
        look_at = time.monotonic() + self.look_seconds
        while True:
            for wish in pending(await self.watches.log(self.watch)):
                await self._grant(wish)
            attention = await self.watches.attention(self.watch)
            if attention.ended or attention.abandoned:
                raise Gone("Nobody was watching for five minutes")
            if attention.seen and time.monotonic() >= look_at:
                look_at = time.monotonic() + self.look_seconds
                await self._look()
            await asyncio.sleep(POLL_SECONDS)

    async def _tell(self, command: Command, given: dict[str, Any], again: bool = False) -> dict[str, Any]:
        async def note(line: dict[str, Any]) -> None:
            if again:
                return
            if "parts" in line:
                await self.watches.add(self.watch, WatchDeploying(parts=line["parts"]))
            elif "part" in line:
                await self.watches.add(self.watch, PartReady(resource=line["part"], seconds=line["seconds"]))

        said = await self.room.tell(self.watch, command, given, note)
        if not said["ok"]:
            raise Refused(said["error"][:400])
        return said

    def _judged(self, said: dict[str, Any]) -> Judged:
        benchmark = self.stack.benchmark
        found = assess(
            *(self.library, benchmark, self.intent, self.last.dots, self.code, said["plan"], said["findings"], {}),
            self.known,
        )
        if self.base is None:
            return found.judged
        expected = {(item.resource, item.job) for item in self.base.judged.losses}
        return found.judged.model_copy(
            update={
                "dots": tuple(item for item in found.judged.dots if item.dot not in self.base.unproven),
                "losses": tuple(item for item in found.judged.losses if (item.resource, item.job) not in expected),
            }
        )

    async def _deploy(self) -> None:
        started = time.monotonic()
        extra, added = adjusted(self.code)
        await self.watches.add(
            self.watch, WatchStarted(stack=self.stack.id, emulator=await self.room.begin(self.watch))
        )
        given = {
            "files": apart(self.code),
            "policies": self.library.policies,
            "region": self.intent.region,
            "adjusted": extra,
        }
        said = await self._tell("deploy", given)
        judged = self._judged(said)
        there = {item["address"] for item in managed(said["plan"])}
        if not there:
            raise Refused(next((item["why"] for item in said["errors"]), "Nothing in this stack could be deployed"))
        held = {item.dot for item in self.last.judged.dots if item.state == "holds"} if self.last.judged else set()
        unproven = tuple(
            dot.id for dot in self.last.dots if dot.resource not in there or dot.id in held & set(judged.open_dots)
        )
        self.base = WatchDeployed(
            seconds=round(time.monotonic() - started, 1),
            dots=self.last.dots,
            judged=judged.model_copy(update={"dots": tuple(item for item in judged.dots if item.dot not in unproven)}),
            left_out=tuple(LeftOut(resource=item["resource"] or THE_REST, why=item["why"]) for item in said["errors"]),
            added=added,
            unproven=unproven,
        )
        await self.watches.add(self.watch, self.base)
        await self.watches.looked(self.watch)

    async def _look(self) -> None:
        assert self.base
        started = time.monotonic()
        try:
            said = await self._tell("look", {})
        except (Refused, SandboxUnavailable) as error:
            self.failures += 1
            log.warning("a look did not work", extra={"fields": {"watch": self.watch, "error": str(error)}})
            if self.failures >= FAILURES or not await self.room.alive(self.watch):
                raise
            return
        self.failures = 0
        if said["news"]:
            changes = tuple(Change.model_validate(item) for item in said.get("drift", ()))
            judged = self._judged(said) if changes else self.base.judged
            before = {item.dot for item in self.base.judged.dots if item.state == "holds"}
            await self.watches.add(
                self.watch,
                WatchChanged(
                    changes=changes,
                    judged=judged,
                    opened=tuple(dot for dot in judged.open_dots if dot in before),
                    seconds=round(time.monotonic() - started, 1),
                ),
            )
        await self.watches.looked(self.watch)

    async def _grant(self, wish: WatchAsked) -> None:
        if wish.wish == "stop":
            raise Gone("It was stopped")
        try:
            if wish.wish == "make_public" and wish.resource:
                await self._tell("make_public", {"resource": wish.resource})
                await self.watches.add(self.watch, BucketOpened(resource=wish.resource))
            else:
                started = time.monotonic()
                judged = self._judged(await self._tell("deploy", {}, again=True))
                seconds = round(time.monotonic() - started, 1)
                await self.watches.add(self.watch, PutBack(judged=judged, seconds=seconds))
                await self.watches.looked(self.watch)
        except Refused as error:
            await self.watches.add(
                self.watch, WishRefused(message=str(error), next_step="Try it again, or stop this watch.")
            )
