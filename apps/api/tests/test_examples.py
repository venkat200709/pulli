import json
import re

import pytest

from pulli import hcl
from pulli.intent import Bucket, Database, Extra, IntentSpec, Network, Sensitivity, Server, Trail
from pulli.library import Library
from pulli.plan import managed
from pulli.sandbox import DockerSandbox
from pulli.screen import screen
from pulli.settings import ROOT
from pulli.stages.allowed import shaped
from pulli.stages.check import check
from pulli.stages.extend import completed, extended, with_lookups
from pulli.stages.validate import validate


async def quiet(step: str, seconds: float) -> None:
    return None


BASE = IntentSpec(
    title="base",
    resources=(
        Network(name="main", purpose="network"),
        Server(name="web", purpose="server"),
        Database(name="orders", purpose="orders"),
        Bucket(name="files", purpose="files"),
        Trail(name="calls", purpose="every API call"),
    ),
    sensitivity=Sensitivity.INTERNAL,
    region="us-east-1",
)


def stack(library: Library) -> str:
    code = library.patterns.stack(BASE)
    have = [block.address for block in hcl.blocks(code)]
    texts = [library.examples.of(kind, f"my_x{at}", have) for at, kind in enumerate(library.examples.texts)]
    for text in texts:
        code = hcl.splice(code, text) if "aws_cloudtrail" not in text else code
    code = completed(library, "", code)
    for path in library.examples.home.glob("beside/*/*.tf"):
        wanted = Extra(type=path.stem, name=f"beside_{path.stem[-4:]}", asked="the words")
        code = extended(code, library.examples.of(wanted.type, wanted.name, have), [wanted])
    return code


def test_an_example_takes_the_name_and_the_network_of_the_stack(library: Library) -> None:
    text = library.examples.of("aws_lb", "front_door", ["aws_vpc.office", "aws_s3_bucket.logs"])
    assert 'resource "aws_lb" "front_door"' in text and '"front-"' in text
    assert "aws_vpc.office.id" in text and "aws_subnet.office_private_a.id" in text
    assert "shop" not in text.replace("shop.example.com", "")


def test_a_block_beside_an_example_is_shown_alone(library: Library) -> None:
    found = hcl.blocks(library.examples.of("aws_lb_listener", "front"))
    assert [block.address for block in found] == ["aws_lb_listener.front"]
    assert library.examples.of("aws_no_such_thing", "x") == ""


def test_what_lives_in_a_network_is_known(library: Library) -> None:
    assert library.examples.need_a_network(["aws_lb"])
    assert not library.examples.need_a_network(["aws_sqs_queue", "aws_dynamodb_table"])


def test_every_setting_of_an_example_is_one_of_the_provider(library: Library) -> None:
    for kind, text in library.examples.texts.items():
        assert kind in library.provider.kinds
        for block in hcl.blocks(text):
            if block.kind == "resource":
                assert set(hcl.settings(block.text)) <= library.provider.kinds[block.labels[0]].keys() | {"depends_on"}


def test_a_part_alone_brings_what_it_points_to_and_keeps_every_setting(library: Library) -> None:
    every = [block for text in library.examples.texts.values() for block in hcl.blocks(text)]
    rights = {"aws_iam_role_policy", "aws_iam_role_policy_attachment"}
    for kind in {block.labels[0] for block in every if block.kind == "resource"} - {"aws_volume_attachment", *rights}:
        base = library.patterns.network() if library.examples.need_a_network([kind]) else ""
        text = library.examples.of(kind, "my_part")
        assert shaped(library.provider, text) == text
        part = next(block.text for block in hcl.blocks(text) if block.labels[:1] == (kind,))
        code = with_lookups(library, completed(library, base, hcl.splice(base, part)))
        have = {block.address for block in hcl.blocks(code)}
        plain = re.sub(r'(?<!\$\{)"(?:[^"\\$]|\\.)*"', '""', code)
        assert {found[0] for found in re.finditer(r"(?<![\w.])(?:data\.)?aws_\w+\.[a-z][\w-]*", plain)} <= have, kind


def test_nobody_guesses_the_role_that_rights_alone_belong_to(library: Library) -> None:
    rights = 'resource "aws_iam_role_policy" "reads" {\n  role = aws_iam_role.jobs.id\n}\n'
    assert completed(library, "", rights).strip() == rights.strip()


def test_the_known_settings_are_those_of_the_provider_in_the_sandbox(library: Library) -> None:
    pinned = json.loads((ROOT / "infra/sandbox/versions.json").read_text())["providers"]["hashicorp/aws"]
    assert library.provider.version == pinned["version"], "run: uv run python ../../scripts/provider.py"


@pytest.mark.sandbox
async def test_every_example_plans_and_opens_nothing(docker: DockerSandbox, library: Library) -> None:
    code = stack(library)
    assert not list(screen(code, True))
    found = await validate(docker, "us-east-1", code, quiet)
    assert not found.problems and found.plan
    trail = next(item["values"] for item in managed(found.plan) if item["type"] == "aws_cloudtrail")
    assert "cloud_watch_logs_role_arn" in trail
    judged = await check(docker, library, library.default_benchmark, BASE, (), found.code, found.plan, quiet)
    assert len(judged.newcomer_results) > 20
    assert not [item for item in judged.newcomer_results if item.state == "open"] and not judged.judged.losses


def test_a_part_may_be_called_like_its_own_neighbour(library: Library) -> None:
    found = [block.address for block in hcl.blocks(library.examples.of("aws_sqs_queue", "jobs_failed"))]
    assert found == ["aws_sqs_queue.jobs_failed", "aws_sqs_queue.jobs_failed_failed"]
