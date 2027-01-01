import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from pulli.api.app import create_app
from pulli.benchmark.answers import AnsweredModel, Answers, read_lines
from pulli.benchmark.cases import Case, cases
from pulli.benchmark.judge import Judge, OpenCheck, Verdict
from pulli.benchmark.needs import Need, UnmetNeed
from pulli.benchmark.numbers import compared, difference, share
from pulli.benchmark.readme import filled, summary, tables
from pulli.benchmark.results import NOW, Incomplete, Result, Results, rejections, result, store
from pulli.benchmark.runs import ARMS, Arm, Attempt, Bench, StoredSandbox
from pulli.library import Library
from pulli.pipeline import Tools
from pulli.prompting import prompt
from pulli.seal import Kolam
from pulli.settings import ROOT, Settings
from pulli.stages.retrieve import Index
from tests.fakes import ACCESS, KMS, READING, TLS, FakeSandbox, block, fenced

BARE = block("")
CASE = Case(id="s3-01", service="S3", request="A bucket for app logs", needs=(Need(kind="aws_s3_bucket"),))
OFF = block("_public_access_block", body="OFF")
STAGES = ("understand", "plain", "told", "generate", "repair")


class Model:
    def __init__(self, *repairs: str, draft: str = BARE + ACCESS) -> None:
        self.repairs = list(repairs)
        self.told = fenced(BARE + ACCESS + TLS + KMS)
        self.draft = fenced(draft)

    def says(self, body: dict[str, Any]) -> str:
        stage = next(name for name in STAGES if body["system"] == prompt(name, "").system)
        if stage == "repair":
            return fenced(self.repairs.pop(0))
        return {"understand": json.dumps(READING), "plain": fenced(BARE), "told": self.told, "generate": self.draft}[
            stage
        ]


def answer_all(batches: Path, says: Callable[[dict[str, Any]], str]) -> int:
    count = 0
    for home in sorted(batches.iterdir()):
        if (home / "answers.jsonl").exists():
            continue
        lines = []
        for item in read_lines(home / "questions.jsonl"):
            said = {"id": item["id"], "model": item["body"]["model"], "digest": "abc", "seconds": 1.5}
            said |= {"response": says(item["body"]), "done_reason": "stop", "eval_count": 5, "prompt_eval_count": 10}
            lines.append(json.dumps(said) + "\n")
            count += 1
        (home / "answers.jsonl").write_text("".join(lines))
    return count


@pytest.fixture
def bench(library: Library, index: Index, kolam: Kolam, tmp_path: Path) -> Callable[[], Bench]:
    (tmp_path / "batches").mkdir()

    def built() -> Bench:
        model = AnsweredModel(Answers(tmp_path / "batches"), "fake", 0)
        sandbox = StoredSandbox(FakeSandbox(), tmp_path / "sandbox")
        kept = Tools(model, sandbox, library, index, kolam, "us-east-1")
        judge = Judge(sandbox, library, "us-east-1")
        return Bench(kept, judge, model, tmp_path / "work", library.default_benchmark)

    return built


async def through(bench: Callable[[], Bench], model: Model, repeats: int = 1) -> tuple[list[Attempt], list[int]]:
    asked = []
    while True:
        mine = bench()
        waiting = await asyncio.gather(
            *(mine.work(CASE, repeat, asyncio.Semaphore(2)) for repeat in range(1, repeats + 1))
        )
        if not sum(waiting):
            paths = sorted((mine.home / "records").glob("*.json"))
            return [Attempt.model_validate_json(path.read_text()) for path in paths], asked
        batches = mine.model.answers.batches
        mine.model.answers.write_batch(f"{len(asked) + 1:03}")
        asked.append(answer_all(batches, model.says))


async def test_every_arm_gets_a_record_and_no_question_is_asked_twice(bench: Callable[[], Bench]) -> None:
    records, asked = await through(bench, Model(TLS + KMS))
    assert asked == [3, 1]
    found = {item.arm: item for item in records}
    assert set(found) == set(ARMS)
    assert [found[arm].passed for arm in ARMS] == [False, True, False, True]
    assert {item.number for item in found["plain"].verdict.open} > {
        item.number for item in found["retrieved"].verdict.open
    }
    assert [turn.accepted for turn in found["repaired"].turns] == [True, True]
    assert len(found["retrieved"].turns) == 1
    assert found["repaired"].output_tokens == found["retrieved"].output_tokens
    assert (found["plain"].output_tokens, found["plain"].prompt_tokens, found["plain"].digest) == (5, 10, "abc")
    assert (await through(bench, Model())) == (records, [])


@pytest.mark.usefixtures("only_the_model")
async def test_a_rejected_repair_leaves_the_draft_and_is_counted(bench: Callable[[], Bench]) -> None:
    records, _ = await through(bench, Model(OFF + TLS, OFF + TLS, OFF + TLS))
    found = {item.arm: item for item in records}
    assert found["repaired"].code == found["retrieved"].code
    assert not found["repaired"].passed
    count, rules = rejections(records)
    assert count == len(found["repaired"].turns) - 1 > 0
    assert [item.rule for item in rules] == ["held"]


async def test_a_sandbox_result_is_kept(tmp_path: Path) -> None:
    inner = FakeSandbox()
    sandbox = StoredSandbox(inner, tmp_path)

    async def quiet(step: str, seconds: float) -> None:
        return None

    given = {"files": {"main.tf": BARE}}
    assert await sandbox.run("validate", given, quiet) == await sandbox.run("validate", given, quiet)
    assert inner.calls == ["validate"]


async def test_a_broken_answer_is_not_valid_and_says_why(bench: Callable[[], Bench]) -> None:
    judge = bench().judge
    said = {
        "I cannot do that.": "no_code",
        fenced(BARE + "BROKEN"): "not_valid",
        fenced('module "x" {\n  source = "terraform-aws-modules/s3-bucket/aws"\n}\n'): "not_allowed",
    }
    for text, why in said.items():
        verdict = await judge.judge(CASE, text)
        assert (verdict.why, verdict.valid, verdict.secure, verdict.intact) == (why, False, False, False)


def test_a_share_of_the_same_values_has_no_spread() -> None:
    assert (share([1, 1, 1]).low, share([1, 1, 1]).high) == (1, 1)
    half = share([0, 1] * 10)
    assert half.value == 0.5 and 0.2 < half.low < 0.5 < half.high < 0.8
    assert half == share([0, 1] * 10)


def test_repeats_of_one_prompt_do_not_count_as_more_prompts() -> None:
    records = [made(case, arm, repeat, case == "a") for case in "ab" for arm in ARMS for repeat in (1, 2, 3)]
    arms, _ = compared(records)
    assert (arms[0].runs, arms[0].passed.value, arms[0].passed.low, arms[0].passed.high) == (6, 0.5, 0, 1)


def test_a_difference_is_taken_prompt_by_prompt() -> None:
    records = [made(case, "told", 1, case != "c") for case in "abc"] + [
        made(case, "plain", 1, case == "c") for case in "abc"
    ]
    found = difference("told", "plain", records)
    assert (found.cases_won, found.cases_lost, found.cases_tied) == (2, 1, 0)
    assert found.points.value == pytest.approx(1 / 3, abs=1e-3)


def made(case: str, arm: Arm, repeat: int, passed: bool) -> Attempt:
    verdict = Verdict(valid=True, dots=2, open=() if passed else (OpenCheck(number="3.1", control="c", resource="r"),))
    return Attempt(
        run=f"{case}-{repeat}-{arm}",
        case=case,
        group="open",
        service="S3",
        arm=arm,
        repeat=repeat,
        model="fake",
        digest="abc",
        verdict=verdict,
        code=BARE,
        prompt_tokens=1,
        output_tokens=1,
        model_seconds=1,
        check_seconds=1,
        cut_off=False,
        answers=("x",),
    )


def published(tmp_path: Path, records: list[Attempt]) -> Path:
    (tmp_path / "batches/001").mkdir(parents=True)
    said = {"id": "x", "machine": "4 x Test"}
    (tmp_path / "batches/001/answers.jsonl").write_text(json.dumps(said) + "\n")
    chosen = [Case(id="a", service="S3", request="A bucket")]
    built = result(
        "fake", records, chosen, Answers(tmp_path / "batches"), {"temperature": 0.2}, "1", "https://example.com"
    )
    store(tmp_path / "results", built, records)
    return tmp_path / "results"


def test_results_are_read_back_run_by_run(tmp_path: Path) -> None:
    records = [made("a", arm, 1, arm == "repaired") for arm in ARMS]
    assert Results(tmp_path / "nothing").found == {}
    found = Results(published(tmp_path, records))
    assert found.found["fake"].machines == {"4 x Test": 1}
    assert [item.passed for item in found.found["fake"].runs] == [False, False, False, True]
    assert found.run("fake", "a-1-repaired") == records[-1]
    assert found.run("fake", "../../secret") is None and found.run("other", "a-1-plain") is None


def test_the_model_with_the_most_runs_comes_first_and_then_the_best(tmp_path: Path) -> None:
    home = published(tmp_path, [made("a", arm, 1, arm == "repaired") for arm in ARMS])
    fake = Results(home).found["fake"]
    [group] = fake.groups
    lost = group.model_copy(update={"arms": tuple(arm for arm in group.arms if arm.arm != "repaired")})
    worse = fake.model_copy(update={"name": "a-worse", "groups": (lost,), "thinking": "off"})
    small = fake.model_copy(update={"name": "a-small", "runs": fake.runs[:2]})
    for item in (worse, small):
        store(home, item, [])
    assert list(Results(home).found) == ["fake", "a-worse", "a-small"]
    assert "`fake`, asked not to think first, each prompt once" in tables([fake.model_copy(update={"thinking": "off"})])


def test_a_result_with_a_run_missing_is_not_published(tmp_path: Path) -> None:
    with pytest.raises(Incomplete):
        published(tmp_path, [made("a", arm, 1, True) for arm in ARMS[1:]])


@pytest.mark.parametrize(("page", "shown"), [("README.md", summary), ("benchmark/README.md", tables)])
def test_the_pages_show_the_numbers_of_the_result_files(page: str, shown: Callable[[list[Result]], str]) -> None:
    text = (ROOT / page).read_text()
    assert filled(text, shown(list(Results(ROOT / "benchmark/results").found.values()))) == text


def test_the_pages_name_each_way_with_its_interval(tmp_path: Path) -> None:
    found = list(Results(published(tmp_path, [made("a", arm, 1, arm == "repaired") for arm in ARMS])).found.values())
    assert "| What Pulli hands over | **100 %** (100 to 100) |" in tables(found)
    assert "| The model alone | **0 %** (0 to 0) |" in tables(found)
    assert "| `fake` alone | **0 %** (0 to 0) |" in summary(found)
    with pytest.raises(ValueError, match="no place"):
        filled("Nothing here", summary(found))


def test_the_first_page_sets_two_versions_beside_each_other(tmp_path: Path) -> None:
    [new] = Results(published(tmp_path, [made("a", arm, 1, arm == "repaired") for arm in ARMS])).found.values()
    [group], [case] = new.groups, new.cases
    new = new.model_copy(update={"cases": (case.model_copy(update={"group": group.group}),)})
    more = new.model_copy(update={"pulli": "0.10.0", "groups": (group, group.model_copy(update={"group": "iac_eval"}))})
    before = new.model_copy(update={"name": "before", "pulli": "0.9.0"})
    [case] = new.cases
    other = new.model_copy(update={"name": "other", "pulli": "0.11.0", "cases": (case.model_copy(update={"id": "b"}),)})
    newest, fullest = summary([more, other, before]).split("\n\n")
    assert newest.splitlines()[-1].startswith("| `fake` with Pulli 0.11.0 |") and "0.10.0" not in newest
    [_, _, alone, first, second] = fullest.splitlines()
    assert alone.startswith("| `fake` alone |") and "not measured" not in alone
    assert first.startswith("| `fake` with Pulli 0.9.0 |") and first.endswith("| not measured |")
    assert second == "| `fake` with Pulli 0.10.0 | **100 %** (100 to 100) | **100 %** (100 to 100) |"


async def test_the_site_shows_every_run_and_says_when_there_is_none(tmp_path: Path) -> None:
    def client(home: Path) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(create_app(Settings(results_dir=home))), base_url="http://test"
        )

    async with client(tmp_path / "nothing") as site:
        assert (await site.get("/api/benchmarks")).json() == []
        assert (await site.get("/api/benchmarks/fake/a-1-plain")).status_code == 404
    lost = made("a", "plain", 1, False)
    gap = UnmetNeed(need=0, kind="aws_s3_bucket", unmet=("keeps_versions",))
    lost = lost.model_copy(update={"verdict": lost.verdict.model_copy(update={"missing": (gap,)})})
    records = [lost, *(made("a", arm, 1, True) for arm in ARMS[1:])]
    async with client(published(tmp_path, records)) as site:
        [listed] = (await site.get("/api/benchmarks")).json()
        assert [item["run"] for item in listed["runs"]] == [f"a-1-{arm}" for arm in ARMS]
        run = (await site.get("/api/benchmarks/fake/a-1-plain")).json()
        assert run["request"] == "A bucket"
        assert run["lacks"] == [{"need": 0, "kind": "aws_s3_bucket", "says": ["does not keep old versions"]}]
        assert (await site.get("/api/benchmarks/fake/..%2Fsecret")).status_code in {404, 422}


def test_the_frozen_prompts_are_the_ones_the_spec_asks_for() -> None:
    found = cases(ROOT / "benchmark")
    counts = {group: sum(item.group == group for item in found) for group in NOW}
    assert counts == {"new_public": 50, "open_public": 190, "open_own": 50}
    assert len({item.id for item in found}) == 240
    assert {item.service for item in found if item.group == "open_own"} == {
        "S3",
        "IAM",
        "VPC",
        "EC2",
        "RDS",
        "CloudTrail",
        "KMS",
    }
