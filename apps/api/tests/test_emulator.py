import asyncio
import re
import time
from typing import Any

import pytest

from pulli import events as ev
from pulli.intake import Given
from pulli.library import Library
from pulli.live.emulation import adjusted
from pulli.live.emulators import AwsEmulator, Emulator, LocalStack, untried
from pulli.live.events import PartReady, PutBack, WatchChanged, WatchDeployed, WatchEnded
from pulli.live.tending import Tending
from pulli.live.watches import Watches
from pulli.live.watchroom import DockerWatchroom
from pulli.migrate import migrate
from pulli.names import new_id
from pulli.pipeline import Pipeline, Tools
from pulli.plan import managed
from pulli.sandbox import DockerSandbox, SandboxUnavailable
from pulli.seal import Kolam
from pulli.settings import Settings
from pulli.stages.check import assess
from pulli.stages.retrieve import Index
from pulli.store import PostgresJournal, Store
from tests.builders import intent
from tests.fakes import FakeModel
from tests.test_sandbox import STACKS, V7
from tests.test_store import URL
from tests.test_tending import Post

pytestmark = pytest.mark.emulator
NOTICE_SECONDS = 30
WITHOUT_A_TOKEN = "localstack/localstack:4.12@sha256:0df3a97da57de03a588c05d9b8f390f15c7033fc7c4512f94619d344bc3cd317"
AWS, LOCALSTACK = AwsEmulator(Settings().emulator_image), LocalStack(WITHOUT_A_TOKEN, "")


@pytest.mark.parametrize(
    ("emulator", "stack"),
    [*((AWS, stack) for stack in STACKS), (LOCALSTACK, "rights")],
    ids=lambda item: item if isinstance(item, str) else item.name,
)
async def test_every_kind_that_pulli_builds_deploys_and_stays_closed(
    emulator: Emulator, library: Library, stack: str
) -> None:
    room = DockerWatchroom(Settings().sandbox_image, emulator)
    spec = intent().model_copy(update={"resources": STACKS[stack], "region": "eu-central-1"})
    code, watch = library.patterns.stack(spec), new_id()
    extra, _ = adjusted(code)
    parts: list[str] = []

    async def note(line: dict[str, Any]) -> None:
        if "part" in line:
            parts.append(line["part"])

    try:
        assert re.fullmatch(rf"{emulator.name} \d+\.\d+(\.\d+)?", await room.begin(watch))
        given = {"files": {"main.tf": code}, "policies": library.policies, "region": spec.region, "adjusted": extra}
        said = await room.tell(watch, "deploy", given, note)
        assert said["ok"], said["error"]
        assert said["errors"] == []
        there = managed(said["plan"])
        assert sorted(parts) == sorted(item["address"] for item in there)
        assert untried(library, emulator.name, {item["type"] for item in there}) == []
        found = assess(library, V7, spec, (), code, said["plan"], said["findings"], {})
        assert [item.dot for item in found.newcomer_results if item.state == "open"] == []
        assert [(item.resource, item.job) for item in found.judged.losses] == []
        look = await room.tell(watch, "look", {})
        assert (look["ok"], look["news"]) == (True, False), look
    finally:
        await room.end(watch)


@pytest.mark.database
@pytest.mark.xdist_group("database")
@pytest.mark.parametrize("emulator", [AWS, LOCALSTACK], ids=lambda item: item.name)
async def test_a_bucket_made_public_opens_the_line_within_thirty_seconds(
    emulator: Emulator, library: Library, index: Index, kolam: Kolam
) -> None:
    migrate(URL)
    settings, store = Settings(), Store(URL)
    room = DockerWatchroom(settings.sandbox_image, emulator)
    post = Post(store, library, index, kolam)
    post.room, post.tending = room, Tending(post.stacks, Watches(store), room, settings.look_seconds)
    given = Given(code=library.patterns.stack(intent()), files=("main.tf",), repair=False)
    run = await store.create(ev.RunCreated(request="A private bucket", benchmark=V7, given=given))
    sandbox = DockerSandbox(settings.sandbox_image, settings.sandbox_seconds)
    await Pipeline(Tools(FakeModel(), sandbox, library, index, kolam, "us-east-1"), PostgresJournal(store, run)).run()
    watch = await post.watches.start(await post.stacks.save(run), 1)
    async with post.tended(watch) as task, post.visited(watch), asyncio.timeout(300):
        while not (deployed := await post.last(watch, WatchDeployed)):
            await asyncio.sleep(0.2)
        assert deployed[0].judged.closed and not deployed[0].unproven and not deployed[0].left_out
        kinds = {part.resource.split(".")[0] for part in await post.last(watch, PartReady)}
        assert untried(library, emulator.name, kinds) == []
        await asyncio.sleep(3)
        started = time.monotonic()
        await post.ask(watch, "make_public", "aws_s3_bucket.logs")
        while not (changed := await post.last(watch, WatchChanged)):
            await asyncio.sleep(0.2)
        took = time.monotonic() - started
        assert set(changed[0].opened) == {
            "s3-block-public-access@aws_s3_bucket.logs",
            "s3-no-public-principal@aws_s3_bucket.logs",
        }
        assert took < NOTICE_SECONDS, took
        await post.ask(watch, "put_back")
        while not (back := await post.last(watch, PutBack)):
            await asyncio.sleep(0.2)
        assert back[0].judged.closed
        await post.ask(watch, "stop")
        await task
        assert await post.last(watch, WatchEnded)
    assert not await room.alive(watch)
    await store.close()


async def test_localstack_without_a_token_says_why_it_stopped(library: Library) -> None:
    settings, watch = Settings(), new_id()
    room = DockerWatchroom(settings.sandbox_image, LocalStack(settings.localstack_image, ""))
    try:
        await room.begin(watch)
        with pytest.raises(SandboxUnavailable, match="token may be missing"):
            await room.tell(watch, "look", {})
    finally:
        await room.end(watch)
