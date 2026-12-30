import json
from collections.abc import AsyncIterator

import pytest

from pulli import events as ev
from pulli.library import Library
from pulli.live.events import StackChecked, StackChecking, StackNotChecked, StackSaved
from pulli.live.recheck import Recheck
from pulli.live.stacks import NotSavable, Stacks, with_checks
from pulli.migrate import migrate
from pulli.pipeline import Pipeline, Tools
from pulli.sandbox import SandboxTimeout
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from pulli.store import PostgresJournal, Store
from tests.fakes import CLOSED, READING, TOOLS, FakeModel, FakeSandbox, fenced
from tests.test_store import CREATED, URL

pytestmark = [pytest.mark.database, pytest.mark.xdist_group("database")]
NEWER = {**TOOLS, "checkov": "newer"}


class Changing(FakeSandbox):
    def __init__(self) -> None:
        super().__init__()
        self.stricter = False
        self.slow = False

    async def run(self, mode, given, on_step):
        if self.slow:
            raise SandboxTimeout("The tools were stopped after 120 seconds")
        result = await super().run(mode, given, on_step)
        for item in result.get("findings", {}).get("opa", []):
            if self.stricter and item["check"] == "pulli.s3_require_tls":
                item["result"] = "fail"
        return result


class Desk:
    def __init__(self, store: Store, library: Library, index: Index, kolam: Kolam) -> None:
        self.store, self.library, self.sandbox = store, library, Changing()
        self.index, self.kolam = index, kolam
        self.stacks = Stacks(store, library)
        self.recheck = Recheck(self.stacks, self.sandbox)

    async def finished(self, code: str = CLOSED) -> str:
        run = await self.store.create(CREATED)
        model = FakeModel(json.dumps(READING), *[fenced(code)] * 4)
        tools = Tools(model, self.sandbox, self.library, self.index, self.kolam, "us-east-1")
        await Pipeline(tools, PostgresJournal(self.store, run)).run()
        return run

    @property
    def now(self) -> dict[str, str]:
        return with_checks(self.sandbox.found, self.library)


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    migrate(URL)


@pytest.fixture
async def desk(library: Library, index: Index, kolam: Kolam) -> AsyncIterator[Desk]:
    store = Store(URL)
    yield Desk(store, library, index, kolam)
    await store.close()


async def test_a_finished_run_is_saved_once_with_what_it_proved(desk: Desk) -> None:
    run = await desk.finished()
    stack = await desk.stacks.save(run)
    assert await desk.stacks.save(run) == stack
    saved, checked = [event.payload for event in await desk.stacks.log(stack)]
    assert isinstance(saved, StackSaved) and saved.run == run
    assert isinstance(checked, StackChecked) and checked.judged and checked.judged.closed
    row = await desk.stacks.get(stack)
    assert row and row.standing["states"] == ["holds"] * 4
    assert row.facts["kinds"][0] == "aws_s3_bucket"
    assert stack not in await desk.stacks.outdated(desk.now)


async def test_a_run_that_proved_nothing_cannot_be_saved(desk: Desk) -> None:
    run = await desk.store.create(CREATED)
    with pytest.raises(NotSavable):
        await desk.stacks.save(run)
    await desk.store.append(run, ev.RunFinished(outcome="closed"))
    with pytest.raises(NotSavable):
        await desk.stacks.save(run)


async def test_a_new_tool_version_opens_the_line_and_says_why(desk: Desk) -> None:
    stack = await desk.stacks.save(await desk.finished())
    desk.sandbox.found, desk.sandbox.stricter = NEWER, True
    assert stack in await desk.stacks.outdated(desk.now)
    said = await desk.recheck.run(stack)
    assert said and said.because == ("Checkov went from test to newer",)
    assert said.opened == ("s3-require-tls@aws_s3_bucket.logs",)
    row = await desk.stacks.get(stack)
    assert row and row.standing["states"].count("open") == 1
    assert stack not in await desk.stacks.outdated(desk.now)
    assert (await desk.stacks.all())[0].id == stack
    desk.sandbox.stricter = False
    again = await desk.recheck.run(stack)
    assert again and (again.opened, again.closed) == ((), ("s3-require-tls@aws_s3_bucket.logs",))
    kinds = [type(event.payload) for event in await desk.stacks.log(stack)]
    assert kinds == [StackSaved, StackChecked, *[StackChecking, StackChecked] * 2]


async def test_a_check_that_could_not_run_changes_no_verdict(desk: Desk) -> None:
    stack = await desk.stacks.save(await desk.finished())
    desk.sandbox.found, desk.sandbox.slow = NEWER, True
    assert await desk.recheck.run(stack) is None
    last = (await desk.stacks.log(stack))[-1].payload
    assert isinstance(last, StackNotChecked)
    row = await desk.stacks.get(stack)
    assert row and row.standing["states"] == ["holds"] * 4
    assert stack not in await desk.stacks.outdated(desk.now)


async def test_code_that_a_new_version_refuses_is_no_longer_closed(desk: Desk) -> None:
    stack = await desk.stacks.save(await desk.finished())
    desk.sandbox.found, desk.sandbox.broken = NEWER, lambda code: True
    said = await desk.recheck.run(stack)
    assert said and said.judged is None and said.problems[0].summary == "Unsupported argument"
    row = await desk.stacks.get(stack)
    assert row and row.standing["valid"] is False


async def test_a_new_control_joins_at_the_next_check(desk: Desk, library: Library, monkeypatch) -> None:
    slug = "s3-require-tls"
    kept = library.controls.pop(slug)
    try:
        stack = await desk.stacks.save(await desk.finished())
    finally:
        library.controls[slug] = kept
    row = await desk.stacks.get(stack)
    assert row and len(row.standing["states"]) == 3
    said = await desk.recheck.run(stack)
    assert said and said.joined == ("s3-require-tls@aws_s3_bucket.logs",)
    assert len(said.dots) == 4


async def test_a_removed_stack_is_gone_and_its_run_can_be_saved_again(desk: Desk) -> None:
    run = await desk.finished()
    stack = await desk.stacks.save(run)
    await desk.stacks.remove(stack)
    assert await desk.stacks.get(stack) is None
    assert await desk.recheck.run(stack) is None
    assert await desk.stacks.save(run) != stack
