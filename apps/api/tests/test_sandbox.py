import asyncio
import re
from pathlib import Path
from typing import Any

import pytest

from pulli import hcl
from pulli.dots import dots_for, fixed
from pulli.intent import (
    Bucket,
    Database,
    Folder,
    Group,
    Key,
    Network,
    PasswordPolicy,
    Port,
    Required,
    Role,
    Server,
    Subnets,
    Trail,
)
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
    valid = await validate(docker, intent().region, "\n".join(code for _, code in given.values()), quiet)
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


STACKS: dict[str, tuple[Required, ...]] = {
    "storage": (
        Bucket(name="photos", purpose="photos", keeps_versions=True, expires_after_days=45),
        Bucket(name="old_mail", purpose="mail", expires_after_days=400, own_key=True),
        Bucket(name="reports", purpose="reports", read_by=("111111111111", "222222222222")),
        Bucket(name="access", purpose="access logs", receives_access_logs=True),
        Trail(name="calls", purpose="every API call", keeps_versions=True, expires_after_days=365),
        Key(name="signing", purpose="signs releases"),
        PasswordPolicy(name="account", purpose="long passwords"),
    ),
    "web": (
        Network(name="shop_net", purpose="the shop"),
        Bucket(name="avatars", purpose="faces"),
        Bucket(name="id_scans", purpose="scans", own_key=True),
        Server(name="shop", purpose="the shop", open_to_internet=True, stores_in=("avatars",)),
        Server(name="worker", purpose="nightly jobs", stores_in=("avatars", "id_scans")),
        Database(name="web", purpose="orders", engine="mysql", own_key=True, reached_by=("worker",)),
        Folder(name="uploads", purpose="uploaded files", own_key=True),
        Role(name="builder", purpose="uploads releases"),
        Group(name="analysts", purpose="read reports"),
    ),
    "rights": (
        Bucket(name="scans", purpose="scans", own_key=True),
        Role(name="importer", purpose="adds scans"),
        Group(name="doctors", purpose="read scans"),
    ),
    "details": (
        Network(name="office", purpose="the office", subnets=Subnets(public=3, private=4, zones=3)),
        Bucket(name="dumps", purpose="dumps", archives_after_days=45, expires_after_days=730),
        Bucket(name="films", purpose="films", archives_after_days=10, keeps_versions=True, own_key=True),
        Server(name="web", purpose="the site", open_to_internet=True),
        Key(name="secrets", purpose="encrypts secrets", alias="app/secrets"),
        Key(name="backups", purpose="shares backups", used_by=("111111111111", "222222222222")),
    ),
    "isolated": (
        Network(name="vault", purpose="the vault", isolated=True, subnets=Subnets(private=3, zones=3)),
        Bucket(name="ledgers", purpose="ledgers"),
        Server(name="books", purpose="keeps the books", stores_in=("ledgers",)),
        Database(name="entries", purpose="entries"),
    ),
    "outsiders": (
        Network(name="main", purpose="holds the rest"),
        Server(name="chat", purpose="talks", open_to_internet=True, port=Port(protocol="udp", number=27015)),
        Role(name="inspectors", purpose="look at everything", used_by=("111111111111",), reads_everything=True),
        Group(name="support", purpose="look at everything", reads_everything=True),
    ),
    "alone": (
        Network(name="main", purpose="holds the rest"),
        Database(name="orders", purpose="orders"),
        Folder(name="shared", purpose="shared files"),
    ),
}


@pytest.mark.parametrize("stack", STACKS)
@pytest.mark.parametrize("benchmark", [V7, "cis-aws-5.0.0"])
async def test_the_patterns_close_every_dot_and_do_every_job(
    docker: DockerSandbox, library: Library, stack: str, benchmark: str
) -> None:
    spec = intent().model_copy(update={"resources": STACKS[stack]})
    valid = await validate(docker, spec.region, library.patterns.stack(spec), quiet)
    assert valid.plan is not None, valid.problems
    dots = fixed(library, benchmark, spec)
    checked = await check(docker, library, benchmark, spec, dots, valid.code, valid.plan, quiet)
    assert [item for item in checked.judged.dots if item.state == "open"] == []
    assert checked.judged.losses == ()
    assert checked.newcomers == ()


def repeated(code: str, how: str, index: str) -> str:
    single = [
        item for item in hcl.blocks(code) if item.kind == "resource" and not re.search(r"for_each|count ", item.text)
    ]
    for item in reversed(single):
        code = code[: item.start] + item.text.replace("{\n", f"{{\n  {how}\n", 1) + code[item.end :]
    for item in single:
        code = re.sub(rf"(?<![\w.]){re.escape(item.address)}\.", f"{item.address}{index}.", code)
    return code


@pytest.mark.parametrize("stack", STACKS)
@pytest.mark.parametrize(("how", "index"), [("count = 1", "[0]"), ('for_each = toset(["a"])', '["a"]')])
async def test_the_same_code_in_a_loop_gets_the_same_result(
    docker: DockerSandbox, library: Library, stack: str, how: str, index: str
) -> None:
    spec = intent().model_copy(update={"resources": STACKS[stack]})
    code = repeated(library.patterns.stack(spec), how, index)
    valid = await validate(docker, spec.region, code, quiet)
    assert valid.plan is not None, valid.problems
    checked = await check(docker, library, V7, spec, (), valid.code, valid.plan, quiet)
    assert any(dot.resource.endswith(index) for dot in checked.newcomers)
    assert [item.dot for item in checked.newcomer_results if item.state == "open"] == []


@pytest.mark.parametrize(
    ("code", "summary", "line"),
    [
        ('resource "aws_s3_bucket" "logs" {\n  nope = 1\n}\n', "Unsupported argument", 2),
        ('resource "aws_s3_bucket" "logs" {\n', "Unclosed configuration block", 1),
        ('resource "aws_s3_bucket" "logs" {\n  bucket = var.name\n}\n', "Reference to undeclared input variable", 2),
    ],
)
async def test_an_error_names_its_line(docker: DockerSandbox, code: str, summary: str, line: int) -> None:
    result = await validate(docker, intent().region, code, quiet)
    assert result.plan is None
    assert (result.problems[0].summary, result.problems[0].line) == (summary, line)


async def test_an_error_that_shows_only_once_values_are_known_is_a_fault_of_the_code(docker: DockerSandbox) -> None:
    code = """resource "aws_ebs_volume" "data" {
  availability_zone = "us-east-1a"
  size              = 20
}

resource "aws_instance" "web" {
  ami           = "ami-00000000000000000"
  instance_type = "t3.micro"

  root_block_device {
    volume_id = aws_ebs_volume.data.id
  }
}
"""
    result = await validate(docker, intent().region, code, quiet)
    assert result.plan is None
    assert [(item.summary, item.line) for item in result.problems] == [("Value for unconfigurable attribute", 11)]


async def test_steps_are_reported_as_they_finish_and_code_comes_back_formatted(docker: DockerSandbox) -> None:
    seen: list[str] = []

    async def note(step: str, seconds: float) -> None:
        seen.append(step)

    result = await validate(docker, intent().region, SECURE.replace("  block_public_acls ", " block_public_acls"), note)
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


async def test_a_stack_without_a_resource_gives_an_empty_plan(docker: DockerSandbox) -> None:
    result: dict[str, Any] = await docker.run("validate", {"files": {"main.tf": 'output "x" { value = 1 }'}}, quiet)
    assert result["ok"] and result["plan"]["resource_changes"] == []


@pytest.mark.parametrize("name", ["../" * 9 + "escape.tf", "/etc/escape.tf", "a/../b.tf", "main.sh"])
async def test_a_file_cannot_leave_its_place(docker: DockerSandbox, name: str) -> None:
    result: dict[str, Any] = await docker.run("validate", {"files": {name: "x"}}, quiet)
    assert (result["ok"], result["failed_stage"]) == (False, "receive")
