import io
import json
import zipfile
from pathlib import Path

import pytest

from pulli import actions
from pulli.exports import exported
from pulli.intake import File, NotReadable
from pulli.library import Library
from pulli.pipeline import Tools
from pulli.sandbox import SandboxUnavailable
from pulli.saying import told_all
from pulli.seal import Kolam
from tests.desk import desk, with_answers
from tests.fakes import CLOSED, KMS, READING, TLS, FakeSandbox, block, fenced

NEAR = block("_public_access_block", body="bucket = aws_s3_bucket.logs.id")
OPEN = [File(name="main.tf", text=block("") + "\n" + KMS), File(name="more.tf", text="# rules\n" + TLS)]
SHUT = [File(name="main.tf", text=CLOSED)]


@pytest.fixture
def tools(library: Library, kolam: Kolam) -> Tools:
    return desk(library, kolam)


async def test_a_check_names_the_file_and_line_of_what_is_open(tools: Tools) -> None:
    result = await actions.check(tools, OPEN)
    assert result.verdict is not None
    assert result.verdict.headline == "1 of 4 checks is open"
    (found,) = result.verdict.open
    assert (found.control, found.resource) == ("s3-block-public-access", "aws_s3_bucket.logs")
    assert found.place is not None and (found.place.file, found.place.line) == ("main.tf", 1)
    assert not result.verdict.passes and result.files == {}
    text = told_all(result)
    assert "Block public access (CIS 3.1.4)" in text and "main.tf line 1" in text


async def test_code_that_holds_passes(tools: Tools) -> None:
    result = await actions.check(tools, SHUT, "5.0.0")
    assert result.verdict and result.verdict.passes and result.verdict.closed
    assert result.verdict.benchmark == "cis-aws-5.0.0"
    assert result.verdict.headline.startswith("All ")


async def test_code_that_terraform_refuses_does_not_pass(tools: Tools) -> None:
    files = [File(name="main.tf", text=block("")), File(name="z.tf", text="\n\n" + block("_policy", body="BROKEN"))]
    result = await actions.check(tools, files)
    assert result.verdict and not result.verdict.passes
    (fault,) = result.verdict.faults
    assert fault.place is not None and (fault.place.file, fault.place.line) == ("z.tf", 4)
    assert "Unsupported argument" in told_all(result)


async def test_a_refused_file_says_where(tools: Tools) -> None:
    code = block("") + '\n# checkov:skip=CKV_AWS_53\nresource "null_resource" "x" {\n}\n'
    result = await actions.check(tools, [File(name="main.tf", text=code)])
    assert result.verdict and [fault.place.line for fault in result.verdict.faults if fault.place] == [5, 6]


async def test_a_repair_returns_only_the_files_it_changed(tools: Tools) -> None:
    result = await actions.fix(with_answers(tools, fenced(NEAR)), OPEN)
    assert result.verdict and result.verdict.closed
    assert list(result.files) == ["main.tf"]
    assert result.files["main.tf"].startswith(OPEN[0].text.split("\n\n")[0])
    assert "public_access_block" in result.files["main.tf"]
    assert result.rounds == ("Round 1 was accepted, 0 open",)


async def test_a_rejected_repair_changes_nothing(tools: Tools) -> None:
    worse = [fenced(block("_policy", body="PUBLIC"))] * 3
    result = await actions.fix(with_answers(tools, *worse), OPEN)
    assert result.files == {} and result.verdict and not result.verdict.passes
    assert len(result.rounds) == 3 and all("rejected" in said for said in result.rounds)


async def test_a_request_becomes_files(tools: Tools) -> None:
    result = await actions.gen(with_answers(tools, json.dumps(READING), fenced(CLOSED)), "A bucket for app logs")
    assert result.verdict and result.verdict.closed
    assert set(result.files) == {"main.tf", "providers.tf"}


async def test_a_question_waits_for_an_answer(tools: Tools) -> None:
    reading = json.dumps({**READING, "readers": "everyone"})
    asked = await actions.gen(with_answers(tools, reading), "A bucket for app logs")
    assert asked.question is not None and asked.verdict is None
    with pytest.raises(actions.Stopped, match="not one of the answers"):
        await actions.gen(with_answers(tools, reading), "A bucket for app logs", answer="perhaps")
    choice = asked.question.choices[0].id
    result = await actions.gen(with_answers(tools, reading, fenced(CLOSED)), "A bucket for app logs", answer=choice)
    assert result.verdict and result.verdict.passes


async def test_a_fault_in_the_tools_is_not_a_verdict(library: Library, kolam: Kolam) -> None:
    class Down(FakeSandbox):
        async def run(self, *_: object) -> dict[str, object]:
            raise SandboxUnavailable("Docker is not answering")

    with pytest.raises(actions.Stopped, match="Docker is not answering"):
        await actions.check(desk(library, kolam, sandbox=Down()), SHUT)


async def test_what_cannot_be_read_is_refused_at_once(tools: Tools) -> None:
    with pytest.raises(NotReadable):
        await actions.check(tools, [File(name="main.tf", text="locals {}")])
    with pytest.raises(actions.Stopped, match=r"9\.9\.9") as stopped:
        await actions.check(tools, SHUT, "9.9.9")
    assert stopped.value.next_step == "Use 7.1.0 or 5.0.0."


async def test_every_export_holds_the_verdict(tools: Tools, tmp_path: Path) -> None:
    hostile = 'resource "aws_s3_bucket" "logs" {\n  # #import "@preview/evil:1.0.0" \\ $x$ தமிழ் <a>\n}\n'
    result = await actions.check(tools, [File(name="main.tf", text=hostile)])
    told = json.loads(exported("json", tools.library, result))
    assert told["verdict"]["passes"] is False and told["verdict"]["headline"] == "3 of 4 checks are open"
    run = json.loads(exported("sarif", tools.library, result))["runs"][0]
    assert [item["level"] for item in run["results"]] == ["error"] * 3
    for item in run["results"]:
        assert run["tool"]["driver"]["rules"][item["ruleIndex"]]["id"] == item["ruleId"]
        place = item["locations"][0]["physicalLocation"]
        assert place["artifactLocation"]["uri"] == "main.tf" and place["region"]["startLine"] == 1
    assert exported("pdf", tools.library, result).startswith(b"%PDF-")
    with zipfile.ZipFile(io.BytesIO(exported("zip", tools.library, result))) as archive:
        assert any(name.endswith("report.json") for name in archive.namelist())
