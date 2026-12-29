import asyncio
import re
from pathlib import Path
from typing import Any

import pytest

from pulli import hcl
from pulli.dots import Dot, fixed
from pulli.intent import Required, Sensitivity
from pulli.jobs import losses
from pulli.library import Library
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


def renamed(path: Path, suffix: str) -> str:
    code = path.read_text()
    for block in hcl.blocks(code):
        kind, name = block.labels
        code = code.replace(f'"{kind}" "{name}"', f'"{kind}" "{name}_{suffix}"')
        code = re.sub(rf"\b{kind}\.{name}\b", f"{kind}.{name}_{suffix}", code)
    return code


def case(path: Path) -> str:
    return re.sub(r"\W", "_", f"{path.parent.parent.name}_{path.parent.name}").replace("s3_", "", 1)[:34]


async def test_every_control_holds_and_opens_on_its_own_fixtures(docker: DockerSandbox, library: Library) -> None:
    spec = intent(*("logs",))
    code = "\n".join(renamed(path, case(path)) for path in FIXTURES)
    every = tuple(
        Dot(**{**dot.model_dump(), "id": f"{dot.control}@{address}", "resource": address})
        for path in FIXTURES
        for dot in fixed(library, V7, spec)
        for address in [f"aws_s3_bucket.logs_{case(path)}"]
        if dot.control == path.parent.parent.name
    )
    valid = await validate(docker, spec, code, quiet)
    assert valid.problems == ()
    assert valid.plan is not None
    checked = await check(docker, library, V7, spec, every, valid.code, valid.plan, quiet)
    states = {dot.dot.split("@")[1]: dot.state for dot in checked.judged.dots}
    expected = {
        f"aws_s3_bucket.logs_{case(path)}": "holds" if path.parent.name.startswith("pass") else "open"
        for path in FIXTURES
    }
    assert states == expected
    for control in library.controls:
        names = {path.parent.name.split("-")[0] for path in FIXTURES if path.parent.parent.name == control}
        assert names == {"pass", "fail"}


async def test_every_job_pattern_does_its_job(docker: DockerSandbox, library: Library) -> None:
    code = "".join(
        (ROOT / "controls/jobs" / job / "main.tf").read_text() for job in ("keeps_versions", "expires_after")
    )
    code = hcl.splice("", code)
    code = hcl.splice(code, (ROOT / "controls/jobs/own_key/main.tf").read_text())
    named = Required(name="logs", purpose="logs", keeps_versions=True, expires_after_days=30)
    spec = intent(sensitivity=Sensitivity.CONFIDENTIAL).model_copy(update={"resources": (named,)})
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
