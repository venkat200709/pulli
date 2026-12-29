import asyncio
import re
from pathlib import Path
from typing import Any

import pytest

from pulli import hcl
from pulli.dots import dots_for
from pulli.intent import Required, Sensitivity
from pulli.jobs import losses
from pulli.library import Library
from pulli.plan import managed, without_index
from pulli.sandbox import DockerSandbox, SandboxTimeout
from pulli.stages.check import check
from pulli.stages.validate import validate
from tests.builders import SECURE, intent
from tests.conftest import ROOT

pytestmark = pytest.mark.sandbox

FIXTURES = sorted((ROOT / "controls/fixtures").glob("*/*/main.tf"))
V7 = "cis-aws-7.1.0"


async def quiet(step: str, seconds: float) -> None:
    return None


SERVICES = sorted({path.parent.parent.name.split("-")[0] for path in FIXTURES})


def distinct(path: Path, library: Library) -> tuple[str, str]:
    code, suffix = path.read_text(), re.sub(r"\W", "_", f"{path.parent.parent.name}_{path.parent.name}")
    kinds = library.controls[path.parent.parent.name].applies_to
    blocks = hcl.blocks(code)
    main = next(block.address for block in blocks if block.kind == "resource" and block.labels[0] in kinds)
    for kind, label in (block.labels for block in blocks):
        code = hcl.renamed(code, kind, label, f"{label}_{suffix}")
    return f"{main}_{suffix}", code


@pytest.mark.parametrize("service", SERVICES)
async def test_every_control_holds_and_opens_on_its_own_fixtures(
    docker: DockerSandbox, library: Library, service: str
) -> None:
    paths = [path for path in FIXTURES if path.parent.parent.name.startswith(f"{service}-")]
    given = {path: distinct(path, library) for path in paths}
    valid = await validate(docker, intent(), "\n".join(code for _, code in given.values()), quiet)
    assert valid.plan is not None, valid.problems
    planned = [item["address"] for item in managed(valid.plan)]
    dots, expected = [], {}
    for path, (address, _) in given.items():
        for name in [name for name in planned if without_index(name) == address]:
            dots += [dot for dot in dots_for(library, V7, name) if dot.control == path.parent.parent.name]
            expected[dots[-1].id] = "holds" if path.parent.name.startswith("pass") else "open"
    assert len(expected) == len(paths)
    checked = await check(docker, library, V7, intent(), tuple(dots), valid.code, valid.plan, quiet)
    assert {item.dot: item.state for item in checked.judged.dots} == expected
    for item in checked.judged.dots:
        assert item.state == "holds" or any(part.result == "fail" for part in item.evidence), item.dot


@pytest.mark.parametrize("keeps", [True, False])
async def test_every_job_pattern_does_its_job(docker: DockerSandbox, library: Library, keeps: bool) -> None:
    named = Required(name="logs", purpose="logs", keeps_versions=keeps, expires_after_days=30)
    spec = intent(sensitivity=Sensitivity.CONFIDENTIAL).model_copy(update={"resources": (named,)})
    code = 'resource "aws_s3_bucket" "logs" {}\n'
    for job in spec.jobs(named):
        code = hcl.splice(code, library.job_snippet(job.kind, "logs"))
    valid = await validate(docker, spec, code, quiet)
    assert valid.plan is not None, valid.problems
    assert losses(spec, valid.plan) == ()


@pytest.mark.parametrize(
    ("code", "summary", "line"),
    [
        ('resource "aws_s3_bucket" "logs" {\n  nope = 1\n}\n', "Unsupported argument", 2),
        ('resource "aws_s3_bucket" "logs" {\n', "Unclosed configuration block", 1),
        ('resource "aws_s3_bucket" "logs" {\n  bucket = var.name\n}\n', "Reference to undeclared input variable", 2),
    ],
)
async def test_an_error_names_its_line(docker: DockerSandbox, code: str, summary: str, line: int) -> None:
    result = await validate(docker, intent(), code, quiet)
    assert result.plan is None
    assert (result.problems[0].summary, result.problems[0].line) == (summary, line)


async def test_steps_are_reported_as_they_finish_and_code_comes_back_formatted(docker: DockerSandbox) -> None:
    seen: list[str] = []

    async def note(step: str, seconds: float) -> None:
        seen.append(step)

    result = await validate(docker, intent(), SECURE.replace("  block_public_acls ", " block_public_acls"), note)
    assert result.code == SECURE
    assert seen[:2] == ["fmt", "init"]
    assert set(seen) == {"fmt", "init", "validate", "plan", "show", "resolve"}


async def test_a_slow_sandbox_is_stopped_and_removed() -> None:
    slow = DockerSandbox("pulli/sandbox:local", 2, "pulli-slow")
    with pytest.raises(SandboxTimeout):
        await slow.run("validate", {"files": {"main.tf": SECURE}}, quiet)
    listed = await asyncio.create_subprocess_exec(
        "docker", "ps", "--quiet", "--filter", "name=pulli-slow", stdout=asyncio.subprocess.PIPE
    )
    assert (await listed.communicate())[0] == b""


@pytest.mark.parametrize("name", ["../escape.tf", "main.sh", "a/b.tf"])
async def test_only_plain_file_names_are_written(docker: DockerSandbox, name: str) -> None:
    result: dict[str, Any] = await docker.run("validate", {"files": {name: "x"}}, quiet)
    assert (result["ok"], result["failed_stage"]) == (False, "receive")
