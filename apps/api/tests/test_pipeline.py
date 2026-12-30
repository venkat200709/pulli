import io
import json
import zipfile
from itertools import pairwise
from typing import Any

import pytest

from pulli import events as ev
from pulli.library import Library
from pulli.models.base import ModelUnavailable
from pulli.sandbox import Mode, OnStep
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from pulli.state import fold
from tests.fakes import ACCESS, CLOSED, KMS, READING, TLS, Bench, FailingJournal, FakeModel, FakeSandbox, block, fenced

BARE = block("")


@pytest.fixture(scope="module")
def bench(library: Library, index: Index, kolam: Kolam) -> Bench:
    return Bench(library, index, kolam)


def reasons(state) -> list[list[str]]:
    return [[reason.message for reason in item.reasons] for item in state.rounds]


async def test_a_good_first_draft_closes_without_a_repair(bench: Bench) -> None:
    state, _, model = await bench.run(fenced(CLOSED))
    assert (state.outcome, len(state.rounds), len(model.prompts)) == ("closed", 1, 2)


async def test_an_open_line_gets_the_tested_blocks_back_without_the_model(bench: Bench) -> None:
    state, journal, model = await bench.run(fenced(BARE + ACCESS))
    assert (state.outcome, state.current, len(model.prompts)) == ("closed", 1, 2)
    assert "SecureTransport" in state.standing.code
    written = [event.payload for event in await journal.events() if event.payload.type == "code.written"]
    assert [item.use.output_tokens for item in written] == [1, 0]


async def test_a_broken_block_gets_its_tested_version_back_and_an_invented_one_goes(bench: Bench) -> None:
    broken = block("_versioning", body="BROKEN = true")
    state, _, model = await bench.run(fenced(CLOSED + broken))
    assert (state.outcome, state.current, len(model.prompts)) == ("closed", 1, 2)
    assert "BROKEN" not in state.standing.code and TLS.strip() in state.standing.code


async def test_the_whole_tested_stack_follows_when_its_blocks_alone_do_not_help(bench: Bench) -> None:
    faulty = FakeSandbox(broken=lambda code: "KEEP" in code)
    keeps = block("_policy", body="TLS KEEP")
    state, _, model = await bench.run(fenced(keeps + BARE), sandbox=faulty)
    assert state.outcome == "closed" and "KEEP" not in state.standing.code
    assert len(model.prompts) == 2


@pytest.mark.usefixtures("only_the_model")
async def test_a_repair_closes_what_is_open(bench: Bench) -> None:
    state, _, model = await bench.run(fenced(BARE + ACCESS), fenced(TLS + KMS))
    assert (state.outcome, state.current) == ("closed", 1)
    asked = model.prompts[-1].user
    assert "pulli.s3_require_tls" in asked and "pulli.s3_encryption" in asked
    assert "Block public access" not in asked


@pytest.mark.usefixtures("only_the_model")
async def test_a_repair_that_breaks_a_check_is_rejected_and_the_old_code_stays(bench: Bench) -> None:
    off = block("_public_access_block", body="OFF")
    state, _, model = await bench.run(fenced(BARE + ACCESS), fenced(off + TLS), fenced(TLS + KMS))
    assert [item.accepted for item in state.rounds] == [True, False, True]
    assert "CKV_AWS_53 on aws_s3_bucket_public_access_block.logs held before and does not now" in reasons(state)[1]
    assert "Earlier repairs were rejected" in model.prompts[-1].user
    assert "OFF" not in state.standing.code
    assert state.outcome == "closed"


@pytest.mark.usefixtures("only_the_model")
async def test_a_key_that_anyone_may_use_opens_the_line_and_is_shown_to_the_model(bench: Bench) -> None:
    key = 'resource "aws_kms_key" "logs" {{\n  {}\n}}\n'
    state, _, model = await bench.run(fenced(CLOSED + key.format("PUBLIC")), fenced(key.format("")))
    [opened] = [item for item in state.rounds[0].judged.dots if item.state == "open"]
    [failed] = [item for item in opened.evidence if item.result == "fail"]
    assert (failed.resource, failed.line) == ("aws_kms_key.logs", CLOSED.count("\n") + 1)
    assert "PUBLIC" in model.prompts[-1].user
    assert (state.outcome, state.current) == ("closed", 1)


@pytest.mark.usefixtures("only_the_model")
async def test_an_invalid_draft_is_repaired_with_the_error(bench: Bench) -> None:
    state, _, model = await bench.run(fenced(block("", body="BROKEN")), fenced(CLOSED))
    assert "Unsupported argument (line 2). BROKEN" in model.prompts[-1].user
    assert (state.outcome, state.current) == ("closed", 1)


async def test_a_missing_job_is_repaired_with_its_own_pattern_only(bench: Bench) -> None:
    said = {**READING, "buckets": [{**READING["buckets"][0], "keeps_old_versions": True, "deletes_after_days": 30}]}
    request = "A private bucket for app logs that keeps old versions for 30 days"
    kept = fenced(CLOSED + block("_versioning"))
    state, _, model = await bench.run(kept, kept, kept, kept, request=request, reading=said)
    asked = model.prompts[2].user
    assert "It must delete objects after 30 days" in asked
    assert "aws_s3_bucket_lifecycle_configuration" in asked
    assert "To keep old versions of its objects" not in asked
    assert state.outcome == "open"


@pytest.mark.usefixtures("only_the_model")
async def test_a_broken_block_is_repaired_with_a_pattern_and_without_the_rest(bench: Bench) -> None:
    access = block("_public_access_block", body="BROKEN")
    state, _, model = await bench.run(fenced(BARE + access + TLS + KMS), fenced(ACCESS))
    asked = model.prompts[-1].user
    assert "BROKEN" in asked and "TLS" not in asked
    assert "restrict_public_buckets = true" in asked
    assert "Required resources" not in asked and "sse_algorithm" not in asked
    assert (state.outcome, state.current) == ("closed", 1)


def part(address: str, body: str = "") -> str:
    kind, name = address.split(".")
    return f'resource "{kind}" "{name}" {{\n  {body}\n}}\n'


SHOP = {
    **READING,
    "buckets": [],
    "others": [
        {"kind": "server", "name": "web", "purpose": "the shop", "open_to_internet": True},
        {"kind": "database", "name": "orders", "purpose": "orders", "open_to_internet": False},
    ],
}
SHOP_REQUEST = "A public web server and a Postgres database for orders"


async def test_each_part_is_written_by_itself_and_only_once(bench: Bench) -> None:
    server = part("aws_instance.web", "MINE") + part("aws_security_group.web") + part("aws_vpc.main", "NOT_YOURS")
    database = part("aws_db_instance.orders") + part("aws_security_group.web", "NOT_YOURS")
    answers = [fenced(server), fenced(database), *[fenced(server)] * 3]
    state, _, model = await bench.run(*answers, request=SHOP_REQUEST, reading=SHOP)
    code = state.rounds[0].code
    assert [code.count(f'"{kind}"') for kind in ("aws_vpc", "aws_instance", "aws_db_instance")] == [1, 1, 1]
    assert "MINE" in code and "NOT_YOURS" not in code
    asked = [item.user.split("The part to write now:")[1] for item in model.prompts[1:3]]
    assert "aws_vpc_security_group_ingress_rule" in asked[0] and "0.0.0.0/0" in asked[0]
    assert "referenced_security_group_id = aws_security_group.web.id" in asked[1]
    assert "It has 8 blocks" in asked[0] and "8. aws_instance.web" in asked[0]
    met = asked[1].split("It already meets CIS ")[1].split(". Add")[0].split(", ")
    assert "3.2.1" in met and "4.7" not in met


async def test_a_network_nobody_asked_for_comes_from_the_tested_example(bench: Bench) -> None:
    state, _, model = await bench.run(*[fenced(part("aws_instance.web"))] * 5, request=SHOP_REQUEST, reading=SHOP)
    assert "aws_flow_log" in state.rounds[0].code
    assert not any("The part to write now:\n- aws_vpc" in item.user for item in model.prompts)
    network = {"kind": "network", "name": "shop", "purpose": "the shop", "open_to_internet": False}
    asked_for = {**SHOP, "others": [network]}
    _, _, model = await bench.run(
        *[fenced(part("aws_vpc.shop"))] * 4, request="A private network for the shop", reading=asked_for
    )
    assert "The part to write now:\n- aws_vpc.shop" in model.prompts[1].user


@pytest.mark.usefixtures("only_the_model")
async def test_a_block_that_was_cut_off_is_left_out_and_its_checks_stay_open(bench: Bench) -> None:
    cut = "```hcl\n" + BARE + TLS + KMS + 'resource "aws_s3_bucket_public_access_block" "logs" {\n  block'
    state, _, model = await bench.run(cut, fenced(ACCESS))
    assert "block_public_acls       = true" in model.prompts[-1].user
    assert [len(item.judged.open_dots) for item in state.rounds] == [1, 0]
    assert state.outcome == "closed"


async def test_a_fault_in_our_tools_is_not_blamed_on_the_code(bench: Bench) -> None:
    class Faulty(FakeSandbox):
        async def run(self, mode: Mode, given: dict[str, Any], on_step: OnStep) -> dict[str, Any]:
            return {"ok": False, "failed_stage": "resolve", "error": "no test state", "problems": []}

    state, journal, _ = await bench.run(fenced(CLOSED), sandbox=Faulty())
    assert state.failed.message == "Pulli could not plan this code, at resolve: no test state"
    assert state.failed.next_step.startswith("The fault is in Pulli")
    assert state.rounds[0].problems == ()
    again = await bench.pipeline(FakeModel(), journal).run()
    assert again.outcome == "closed"


@pytest.mark.usefixtures("only_the_model")
async def test_refused_code_never_reaches_the_tools(bench: Bench) -> None:
    sandbox, hostile = FakeSandbox(), 'data "external" "x" {\n}\n'
    state, _, _ = await bench.run(*[fenced(CLOSED + hostile)] * 4, sandbox=sandbox)
    assert sandbox.calls == []
    assert state.outcome == "invalid"
    assert reasons(state)[1][0].startswith("It was refused: The external data source")


@pytest.mark.usefixtures("only_the_model")
async def test_a_refused_block_goes_away_when_the_repair_leaves_it_out(bench: Bench) -> None:
    hostile = 'data "external" "x" {\n}\n'
    state, _, model = await bench.run(fenced(CLOSED + hostile), fenced("locals {\n}\n"))
    assert "aws_s3_bucket" not in model.prompts[-1].user.split("Problems:")[0]
    assert state.outcome == "closed"


@pytest.mark.usefixtures("only_the_model")
async def test_a_repair_that_deletes_the_bucket_is_rejected(bench: Bench) -> None:
    broken = block("", body="BROKEN")
    state, _, _ = await bench.run(fenced(broken + ACCESS), fenced(ACCESS), fenced(BARE + ACCESS + TLS + KMS))
    assert reasons(state)[1] == ["It deleted aws_s3_bucket.logs"]
    assert state.outcome == "closed"


@pytest.mark.usefixtures("only_the_model")
async def test_three_rounds_is_the_limit(bench: Bench) -> None:
    state, _, model = await bench.run(*[fenced(BARE)] * 4)
    assert (state.outcome, state.last.number, len(model.prompts)) == ("open", 3, 5)


@pytest.mark.usefixtures("only_the_model")
async def test_an_answer_without_code_uses_up_a_round(bench: Bench) -> None:
    state, _, _ = await bench.run(fenced(BARE), "I cannot do that.", fenced(ACCESS + TLS + KMS))
    assert reasons(state)[1] == ["The answer was not usable: The answer held no complete Terraform block"]
    assert state.outcome == "closed"


async def test_a_new_bucket_joins_after_the_round_and_counts_at_the_gate(bench: Bench) -> None:
    state, journal, _ = await bench.run(fenced(CLOSED + block("", "access")), *[fenced(BARE)] * 3)
    joined = [item.payload for item in await journal.events() if isinstance(item.payload, ev.DotsJoined)]
    assert [len(item.dots) for item in joined] == [4]
    assert joined[0].reason == "The first draft added aws_s3_bucket.access, so its checks count too."
    assert (len(state.dots), state.outcome) == (8, "open")


async def test_a_model_that_is_down_leaves_a_run_that_can_continue(bench: Bench) -> None:
    state, journal, _ = await bench.run(ModelUnavailable("Ollama is not answering"))
    assert state.failed.message == "Ollama is not answering"
    again = await bench.pipeline(FakeModel(fenced(CLOSED)), journal).run()
    assert (again.outcome, again.failed) == ("closed", None)


@pytest.mark.usefixtures("only_the_model")
@pytest.mark.parametrize("stop_after", range(2, 40, 3))
async def test_an_interrupted_run_continues_without_repeating_a_finished_stage(bench: Bench, stop_after: int) -> None:
    answers = [json.dumps(READING), fenced(BARE + ACCESS), fenced(TLS + KMS)]
    journal = FailingJournal("run-1", stop_after)
    await journal.append(ev.RunCreated(request="A bucket for app logs", benchmark="cis-aws-7.1.0"))
    model = FakeModel(*answers)
    try:
        await bench.pipeline(model, journal).run()
    except ConnectionError:
        journal.stop_after = 10_000
        done = fold("run-1", [item.payload for item in await journal.events()])
        written = sum(item.code is not None for item in done.rounds)
        model = FakeModel(*answers[(done.intent is not None) + written :])
        await bench.pipeline(model, journal).run()
    events = [item.payload for item in await journal.events()]
    kept = [(type(item), getattr(item, "round", 0)) for item in events]
    once = (
        ev.IntentRead,
        ev.ControlsFound,
        ev.CodeWritten,
        ev.CodeValidated,
        ev.CodeChecked,
        ev.RoundSettled,
        ev.RunFinished,
    )
    results = [item for item in kept if item[0] in once]
    assert len(results) == len(set(results))
    assert fold("run-1", events).outcome == "closed"


async def test_the_log_is_ordered_and_streams_exactly_the_code(bench: Bench) -> None:
    _, journal, _ = await bench.run(fenced(CLOSED))
    events = await journal.events()
    assert all(after.seq == before.seq + 1 for before, after in pairwise(events))
    streamed = "".join(item.payload.text for item in events if isinstance(item.payload, ev.CodeDelta))
    written = next(item.payload.code for item in events if isinstance(item.payload, ev.CodeWritten))
    assert streamed.strip() == written.strip()


async def test_the_bundle_holds_the_code_the_report_and_matching_sums(bench: Bench) -> None:
    import hashlib

    state, journal, _ = await bench.run(fenced(CLOSED))
    archive = zipfile.ZipFile(io.BytesIO(await journal.fetch(state.proof.bundle)))
    files = {name.removeprefix("run-1/"): archive.read(name) for name in archive.namelist()}
    assert set(files) == {
        "SHA256SUMS",
        "events.jsonl",
        "findings.json",
        "main.tf",
        "plan.json",
        "providers.tf",
        "report.json",
        "seal.svg",
    }
    for line in files["SHA256SUMS"].decode().splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256(files[name]).hexdigest() == digest
    told = json.loads(files["report.json"])
    assert [item["state"] for item in told["checks"]] == ["holds"] * 4
    assert [item["number"] for item in told["not_visible_from_code"]] == ["3.1.2", "3.1.3"]
    assert "run-1" in files["seal.svg"].decode()
