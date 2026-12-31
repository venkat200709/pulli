import json
from ipaddress import ip_network
from itertools import combinations
from typing import Any

import pytest

from pulli import hcl, wishes
from pulli.events import IntentRead
from pulli.intent import AskedSetting, Bucket, Database, Extra, Group, IntentSpec, Network, Sensitivity, Trail
from pulli.invented import invented
from pulli.library import Library
from pulli.provider import distinctive, unsaid
from pulli.ranges import impossible, settled
from pulli.repair_rule import Reason
from pulli.seal import Kolam
from pulli.stages.extend import completed, extended, with_lookups, with_settings
from pulli.stages.notice import Beyond, Noticing, notice, stated
from pulli.stages.prove import left_out, without_a_check
from pulli.stages.retrieve import Index
from pulli.stages.understand import Reading, interpret
from pulli.stages.write import write
from pulli.state import Round, RunState
from tests.fakes import CLOSED, READING, Bench, FakeModel, block, fenced

ACCELERATE = 'resource "aws_s3_bucket_accelerate_configuration" "logs" {\n  bucket = aws_s3_bucket.logs.id\n}\n'


@pytest.fixture(scope="module")
def bench(library: Library, index: Index, kolam: Kolam) -> Bench:
    return Bench(library, index, kolam)


def missing(kind: str, words: str, name: str = "main") -> dict[str, str]:
    return {"type": kind, "name": name, "words": words}


def value(setting: str, wanted: str, words: str) -> dict[str, str]:
    return {"setting": setting, "value": wanted, "words": words}


def rest(*resources: dict[str, str], settings: tuple[dict[str, str], ...] = ()) -> str:
    return json.dumps({"resources": list(resources), "settings": list(settings)})


@pytest.fixture
def spec() -> IntentSpec:
    return IntentSpec(
        title="app-logs",
        resources=(Bucket(name="logs", purpose="app logs"),),
        sensitivity=Sensitivity.INTERNAL,
        region="us-east-1",
    )


async def noticed(
    library: Library, intent: IntentSpec | None, request: str, answer: str, *likely: str
) -> tuple[Any, Any]:
    found, _ = await notice(FakeModel(answer), library, request, intent, likely)
    return [extra.type for extra in found.extras], [item.said for item in found.settings]


@pytest.mark.parametrize(
    ("name", "text", "left"),
    [
        ("aws_vpc_dhcp_options", "DHCP options for the VPC", set()),
        ("aws_s3_bucket_accelerate_configuration", "attach an acclerate configuration to the bucket", {"s3"}),
        ("aws_db_snapshot", "a MySQL database with automatic backups", {"snapshot"}),
        ("tags", "both tagged with names", set()),
    ],
)
def test_the_words_of_a_kind_are_looked_for_in_the_request(name: str, text: str, left: set[str]) -> None:
    assert unsaid(name, text) == left


def test_every_form_of_a_word_counts_as_the_same_word() -> None:
    assert distinctive("logging") == distinctive("logs") == distinctive("logged") == ["log"]
    assert distinctive("policies") == distinctive("policy")


@pytest.mark.parametrize(
    ("request_text", "kind", "words"),
    [
        ("Two private EC2 instances with t3.small", "aws_ec2_instance_state", "Two private EC2 instances"),
        ("a build server with a 200 GB disk", "aws_lightsail_disk", "200 GB disk"),
        ("A MySQL database with automatic backups", "aws_db_snapshot", "automatic backups"),
        ("A role that may create and delete EBS snapshots", "aws_ebs_snapshot", "may create and delete EBS snapshots"),
        ("A highly available PostgreSQL database", "aws_db_proxy", "PostgreSQL database"),
    ],
)
async def test_what_only_sounds_similar_is_not_added(
    library: Library, spec: IntentSpec, request_text: str, kind: str, words: str
) -> None:
    seen = Noticing(library.provider, request_text, {}, ())
    assert kind in seen.types
    assert await noticed(library, spec, request_text, rest(missing(kind, words))) == ([], [])


async def test_what_a_role_may_use_is_not_built(library: Library) -> None:
    request = "A group for support staff who may look at EC2 instances and restart them, and an SSH key"
    group = Group(name="support", purpose="support staff")
    intent = IntentSpec(title="support", resources=(group,), sensitivity=Sensitivity.INTERNAL, region="us-east-1")
    answer = rest(missing("aws_instance", "EC2 instances"))
    assert "aws_instance" in Noticing(library.provider, request, {}, (group,)).types
    assert await noticed(library, intent, request, answer) == ([], [])


async def test_what_the_request_names_is_added_once(library: Library, spec: IntentSpec) -> None:
    request = 'A bucket for app logs with bucket name "team-logs" and transfer acceleration: accelerate configuration'
    kind = "aws_s3_bucket_accelerate_configuration"
    named = value("aws_s3_bucket.logs.bucket", "team-logs", 'bucket name "team-logs"')
    invented = value("aws_s3_bucket.logs.bucket", "logs-of-the-team", 'bucket name "team-logs"')
    asked = missing(kind, "accelerate configuration")
    answer = rest(asked, asked, settings=(named,))
    assert await noticed(library, spec, request, answer) == ([kind], ['bucket = "team-logs"'])
    assert await noticed(library, spec, request, rest(settings=(invented,))) == ([], [])


@pytest.mark.parametrize("text", ["aws_kms_key.main.arn", 'jsonencode({ Version = "2012-10-17" })', "${var.bucket}"])
async def test_code_is_never_taken_as_the_value_of_a_setting(library: Library, spec: IntentSpec, text: str) -> None:
    request = f"A bucket for app logs named {text}"
    answer = rest(settings=(value("aws_s3_bucket.logs.bucket", text, f"named {text}"),))
    assert await noticed(library, spec, request, answer) == ([], [])


async def test_a_request_that_the_plan_covers_asks_the_model_nothing(library: Library, spec: IntentSpec) -> None:
    model = FakeModel()
    found, uses = await notice(model, library, "A bucket for app logs", spec)
    assert (found.extras, found.settings, uses, model.prompts) == ((), (), (), [])


VPC = """resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
}

resource "aws_subnet" "a" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.1.0/24"
}

resource "aws_subnet" "b" {
  vpc_id     = aws_vpc.main.id
  cidr_block = "10.0.2.0/24"
}
"""


@pytest.mark.parametrize(
    "wanted", ["192.168.0.0/16", "172.16.4.0/22", "10.40.0.0/20", "10.0.0.0/12", "10.9.8.0/25", "10.9.8.0/27"]
)
def test_a_network_moves_with_its_subnets(wanted: str) -> None:
    wish = AskedSetting(address="aws_vpc.main", setting="cidr_block", value=f'"{wanted}"', asked=wanted)
    code = with_settings(VPC, [wish])
    texts = [hcl.settings(item.text)["cidr_block"] for item in hcl.blocks(code)]
    whole, *parts = [
        ip_network(item.text[slice(*place)].strip().strip('"'))
        for item, place in zip(hcl.blocks(code), texts, strict=True)
    ]
    assert str(whole) == wanted and wishes.met(wish, code) and not impossible(code)
    assert not any(one.overlaps(other) for one, other in combinations(parts, 2))


def test_address_ranges_that_cannot_work_are_named() -> None:
    outside = VPC.replace("10.0.2.0/24", "10.1.2.0/24")
    twice = VPC.replace("10.0.2.0/24", "10.0.1.128/25")
    small = VPC.replace("10.0.2.0/24", "10.0.2.0/30")
    assert impossible(outside) == ["aws_subnet.b is outside the addresses of aws_vpc.main"]
    assert impossible(twice) == ["aws_subnet.a and aws_subnet.b share addresses"]
    assert impossible(small) == ["aws_subnet.b is smaller than AWS allows"]


def test_a_name_replaces_the_prefix_that_would_clash_with_it() -> None:
    code = 'resource "aws_s3_bucket" "logs" {\n  bucket_prefix = "logs-"\n  force_destroy = false\n}\n'
    wish = AskedSetting(address="aws_s3_bucket.logs", setting="bucket", value='"team-logs"', asked="named team-logs")
    changed = with_settings(code, [wish])
    assert "bucket_prefix" not in changed and 'bucket = "team-logs"' in " ".join(changed.split())


def test_a_fast_disk_gets_the_room_that_aws_asks_for() -> None:
    code = 'resource "aws_db_instance" "main" {\n  allocated_storage = 20\n  storage_type      = "gp3"\n}\n'
    wish = AskedSetting(address="aws_db_instance.main", setting="storage_type", value='"io1"', asked="io1")
    changed = with_settings(code, [wish])
    settings = {name: changed[slice(*place)].strip() for name, place in hcl.settings(changed).items()}
    assert settings == {"allocated_storage": "100", "storage_type": '"io1"', "iops": "1000"}
    roomy = with_settings(code.replace("20", "400"), [wish])
    assert "400" in roomy and "iops" in roomy


def test_an_addition_keeps_every_tested_block_and_drops_what_belongs_to_nothing() -> None:
    wanted = Extra(type="aws_s3_bucket_accelerate_configuration", name="logs", asked="accelerate")
    stray = 'resource "aws_sns_topic" "other" {\n  name = "other"\n}\n'
    answer = block("", body="force_destroy = true") + ACCELERATE.replace('"logs"', '"mine"') + stray
    code = extended(CLOSED, answer, [wanted])
    assert "force_destroy" not in code and "aws_sns_topic" not in code
    assert wishes.met(wanted, code) and code.startswith(CLOSED.rstrip())


ASKED = "A bucket for app logs with an accelerate configuration"
FOUND = rest(missing("aws_s3_bucket_accelerate_configuration", "an accelerate configuration", "logs"))
READ = {**READING, "stack_name": "logs"}


async def test_the_tested_base_comes_first_and_the_rest_is_added(bench: Bench) -> None:
    state, _, model = await bench.run(FOUND, fenced(CLOSED), fenced(ACCELERATE), request=ASKED, reading=READ)
    assert [item.adds for item in state.rounds] == [(), ("aws_s3_bucket_accelerate_configuration.logs",)]
    assert (state.outcome, state.current, state.proof.left_out) == ("closed", 1, ())
    assert without_a_check(state) == ("aws_s3_bucket_accelerate_configuration.logs",)
    assert "aws_s3_bucket_accelerate_configuration.logs" in model.prompts[-1].user
    assert state.rounds[0].code.strip() in state.standing.code


async def test_an_addition_that_never_works_is_left_out_with_its_reason(bench: Bench) -> None:
    kind, asked = "aws_s3_bucket_metadata_configuration", "A bucket for app logs with a metadata configuration"
    broken = fenced(ACCELERATE.replace("aws_s3_bucket_accelerate_configuration", kind).replace("}", "  BROKEN\n}"))
    found = rest(missing(kind, "a metadata configuration", "logs"))
    state, _, _ = await bench.run(found, fenced(CLOSED), *[broken] * 4, request=asked, reading=READ)
    assert (state.outcome, state.current) == ("closed", 0)
    assert kind not in state.standing.code
    assert without_a_check(state) == ()
    [left] = state.proof.left_out
    assert left.what == f"{kind}.logs" and "Unsupported argument" in left.why


async def test_an_addition_that_never_works_becomes_the_tested_example(bench: Bench) -> None:
    broken = fenced(ACCELERATE.replace("}", "  BROKEN\n}"))
    state, _, _ = await bench.run(FOUND, fenced(CLOSED), *[broken] * 4, request=ASKED, reading=READ)
    assert state.outcome == "closed" and state.proof.left_out == ()
    assert "accelerate" in state.standing.code and "BROKEN" not in state.standing.code


async def test_an_addition_that_opens_a_line_is_not_taken(bench: Bench) -> None:
    opens = fenced(ACCELERATE + block("_policy", body="PUBLIC"))
    state, _, _ = await bench.run(FOUND, fenced(CLOSED), *[opens] * 4, request=ASKED, reading=READ)
    assert "PUBLIC" not in state.standing.code
    assert all(dot.state == "holds" for dot in state.standing.judged.dots)


async def test_a_setting_that_opens_a_line_costs_the_addition_no_try(bench: Bench) -> None:
    wanted = value("aws_s3_bucket_policy.logs.policy", "PUBLIC", "a policy PUBLIC")
    kinds = missing("aws_s3_bucket_accelerate_configuration", "an accelerate configuration", "logs")
    asked = f"{ASKED} and a policy PUBLIC"
    closed = CLOSED.replace("TLS", "TLS\n  bucket = aws_s3_bucket.logs.id")
    answers = [rest(kinds, settings=(wanted,)), fenced(closed), *[fenced(ACCELERATE)] * 2]
    state, _, _ = await bench.run(*answers, request=asked, reading=READ)
    assert [item.given_up for item in state.rounds] == [(), ("aws_s3_bucket_policy.logs.policy",), ()]
    assert [item.accepted for item in state.rounds] == [True, False, True]
    assert "accelerate" in state.standing.code and "PUBLIC" not in state.standing.code


async def test_a_setting_that_the_provider_does_not_know_goes_without_another_round(bench: Bench) -> None:
    extra = fenced(ACCELERATE.replace("}", '  transfer_speed = "BROKEN"\n}'))
    asked = f"{ASKED} and a high transfer speed"
    state, _, _ = await bench.run(FOUND, fenced(CLOSED), extra, request=asked, reading=READ)
    assert (state.outcome, state.current, len(state.rounds)) == ("closed", 1, 2)
    assert "BROKEN" not in state.standing.code
    [left] = state.proof.left_out
    assert left.what.startswith("transfer_speed on ") and "does not take it" in left.why


QUEUE = 'resource "aws_sqs_queue" "jobs" {\n  BROKEN\n}\n'


async def test_an_addition_that_fails_gets_its_tested_example_before_the_model_is_asked(bench: Bench) -> None:
    asked = "A bucket for app logs and an SQS queue"
    found = rest(missing("aws_sqs_queue", "an SQS queue", "jobs"))
    state, _, model = await bench.run(found, fenced(CLOSED), fenced(QUEUE), request=asked, reading=READ)
    assert [(item.number, bool(item.adds), item.accepted) for item in state.rounds] == [
        (0, False, True),
        (1, True, False),
        (2, True, True),
    ]
    assert state.outcome == "closed" and state.proof.left_out == ()
    assert "BROKEN" not in state.standing.code and 'resource "aws_sqs_queue" "jobs"' in state.standing.code
    assert "SQS queue" in model.prompts[-1].user and len(state.rounds) == 3


def test_a_part_that_belongs_to_another_one_is_joined_to_it(library: Library) -> None:
    spec = IntentSpec(
        title="calls",
        resources=(Trail(name="record", purpose="every API call"),),
        sensitivity=Sensitivity.INTERNAL,
        region="us-east-1",
    )
    base = library.patterns.stack(spec)
    wanted = Extra(type="aws_cloudwatch_log_group", name="calls", asked="CloudWatch Logs")
    example = library.examples.of(wanted.type, wanted.name, [block.address for block in hcl.blocks(base)])
    code = extended(base, example, [wanted])
    trail = next(block for block in hcl.blocks(code) if block.address == "aws_cloudtrail.record")
    assert "aws_cloudwatch_log_group.calls.arn" in trail.text and "is_multi_region_trail" in trail.text
    assert "aws_iam_role.calls" in {block.address for block in hcl.blocks(code)}


def test_what_the_finished_stack_holds_is_not_called_left_out(spec: IntentSpec) -> None:
    names = ("example public access block", "the address range 9.9.9.9", "the address range 1.1.1.1", "a queue")
    code = 'resource "aws_s3_bucket_public_access_block" "logs" {\n}\n'
    code += 'resource "aws_vpc_dhcp_options" "x" {\n  domain_name_servers = ["9.9.9.9"]\n}\n'
    state = RunState(id="r", intent=spec.model_copy(update={"left_out": names}), rounds=[Round(number=0, code=code)])
    assert [item.what for item in left_out(state)] == ["the address range 1.1.1.1", "a queue"]


def test_a_function_without_a_way_out_is_named(spec: IntentSpec) -> None:
    inside = 'resource "aws_lambda_function" "report" {\n  vpc_config {\n    subnet_ids = []\n  }\n}\n'
    state = RunState(id="r", intent=spec, rounds=[Round(number=0, code=inside)])
    assert [item.what for item in left_out(state)] == ["a way out of the network for aws_lambda_function.report"]
    code = f'{inside}\nresource "aws_nat_gateway" "way" {{\n}}\n'
    assert left_out(RunState(id="r", intent=spec, rounds=[Round(number=0, code=code)])) == ()


def test_a_right_that_was_given_is_not_called_left_out(spec: IntentSpec) -> None:
    names = ("lambda read logs", "lambda read orders")
    code = 'resource "aws_iam_role_policy" "lambda_may" {\n  policy = [aws_s3_bucket.app_logs.arn]\n}\n'
    state = RunState(id="r", intent=spec.model_copy(update={"left_out": names}), rounds=[Round(number=0, code=code)])
    assert [item.what for item in left_out(state)] == ["lambda read orders"]


async def quiet(text: str) -> None:
    return


async def test_an_added_network_alone_needs_no_model(library: Library) -> None:
    beyond = Beyond((Extra(type="aws_lb", name="front", asked="a load balancer"),), (), True)
    reading = Reading.model_validate({**READ, "buckets": [], "others": []})
    read = interpret("Create a load balancer", reading, "us-east-1", beyond)
    assert isinstance(read, IntentRead) and [part.type for part in read.intent.resources] == ["aws_vpc"]
    state = RunState(id="x", request="Create a load balancer", intent=read.intent, rounds=(Round(number=0),))
    code, use, problems = await write(FakeModel(), library, state, quiet)
    assert 'resource "aws_vpc"' in code and use.output_tokens == 0 and problems == ()


@pytest.mark.parametrize(
    ("request_text", "kind"),
    [
        ("A Neptune cluster with a custom parameter group", "aws_neptune_cluster_parameter_group"),
        ("A Neptune instance in a cluster with a parameter group", "aws_neptune_parameter_group"),
    ],
)
async def test_the_group_of_a_cluster_is_the_one_for_clusters(library: Library, request_text: str, kind: str) -> None:
    answer = rest(missing("aws_neptune_parameter_group", "parameter group"))
    found, _ = await noticed(library, None, request_text, answer)
    assert kind in found


async def test_a_database_is_no_part_of_a_cluster_unless_the_request_says_so(library: Library) -> None:
    intent = IntentSpec(
        title="shop",
        resources=(Network(name="main", purpose="network"), Database(name="shop", purpose="orders")),
        sensitivity=Sensitivity.INTERNAL,
        region="us-east-1",
    )
    answer = rest(missing("aws_rds_cluster_instance", "an RDS database instance"))
    assert await noticed(library, intent, "An RDS database instance for orders", answer) == ([], [])


async def test_words_with_a_typing_mistake_still_count(library: Library, spec: IntentSpec) -> None:
    kind, said = "aws_s3_bucket_accelerate_configuration", "Attach an acclerate configuration resource to the bucket"
    answer = rest(missing(kind, "accelerate configuration resource"))
    assert await noticed(library, spec, said, answer) == ([kind], [])


@pytest.mark.parametrize(
    ("request_text", "kinds"),
    [
        ("Set up a small Redshift cluster with a parameter group", ["aws_redshift_cluster"]),
        (
            "Create an SQS queue called jobs, and a DynamoDB table for the results",
            ["aws_sqs_queue", "aws_dynamodb_table"],
        ),
        ("Create a Kinesis stream consumer.", ["aws_kinesis_stream_consumer"]),
        ("A bucket for app logs", []),
        ("Developers who may create a DynamoDB table and delete it", []),
        ("Reads from the SQS queue and writes to an SNS topic", []),
    ],
)
def test_what_is_asked_for_by_its_own_name_is_found_without_the_model(
    library: Library, request_text: str, kinds: list[str]
) -> None:
    assert [item.type for item in stated(Noticing(library.provider, request_text, {}, ()))] == kinds


def test_what_the_model_made_up_is_named() -> None:
    code = """
resource "aws_kinesis_firehose_delivery_stream" "events" {
  name = "events"

  extended_s3_configuration {
    role_arn    = "arn:aws:iam::123456789012:role/firehose"
    bucket_arn  = "arn:aws:s3:::my-bucket"
    kms_key_arn = aws_kms_key.events.arn
  }
}

resource "aws_iam_role_policy_attachment" "events" {
  role       = aws_iam_role.events.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_instance" "web" {
  ami       = "ami-0abcdef1234567890"
  user_data = "curl https://example.com/start"
}

resource "aws_lambda_function" "resize" {
  filename = "resize.zip"
  handler  = "main.handler"
}

resource "aws_s3_bucket" "kept" {
  bucket = "kept-files"
}

resource "aws_iam_role_policy" "events" {
  policy = jsonencode({ Resource = ["arn:aws:s3:::kept-files/*", "${aws_s3_bucket.kept.arn}/*", "arn:aws:logs:*:*:*"] })
}
"""
    assert invented("Deliver events", code) == (
        "arn:aws:iam::123456789012:role/firehose in aws_kinesis_firehose_delivery_stream.events",
        "arn:aws:s3:::my-bucket in aws_kinesis_firehose_delivery_stream.events",
        "ami-0abcdef1234567890 in aws_instance.web",
        "curl https://example.com/start in aws_instance.web",
        "resize.zip in aws_lambda_function.resize",
    )
    known = "Use arn:aws:iam::123456789012:role/firehose, my-bucket, ami-0abcdef1234567890, resize.zip and curl https://example.com/start"
    assert invented(known, code) == ()


def test_what_an_addition_points_to_is_added_too(library: Library) -> None:
    network = Network(name="office", purpose="everything inside")
    before = library.patterns.stack(
        IntentSpec(title="x", resources=(network,), sensitivity=Sensitivity.INTERNAL, region="us-east-1")
    )
    code = f"""{before}

resource "aws_msk_cluster" "events" {{
  subnet_ids = [aws_subnet.one.id, aws_subnet.two.id]
  vpc_id     = aws_vpc.other.id
  bucket     = aws_s3_bucket.broker_logs.id
  role       = aws_iam_role.broker.arn
  group      = data.aws_security_group.mine.id
}}
"""
    done = completed(library, before, code)
    added = {block.address: block.text for block in hcl.blocks(done)}
    assert "aws_vpc.office.id" in added["aws_msk_cluster.events"]
    assert "[aws_subnet.office_private_a.id, aws_subnet.office_private_b.id]" in added["aws_msk_cluster.events"]
    assert {"aws_s3_bucket.broker_logs", "aws_s3_bucket_public_access_block.broker_logs"} <= added.keys()
    assert "aws_iam_role.broker" not in added and "data.aws_security_group.mine" not in added
    assert done.startswith(before.strip()[:200])


def test_a_bucket_that_comes_along_is_closed_like_any_other(library: Library) -> None:
    before = 'resource "aws_s3_bucket" "mine" {\n}\n'
    code = f"""{before}
resource "aws_s3_bucket" "app" {{
}}

resource "aws_s3_bucket_public_access_block" "shut" {{
  bucket = aws_s3_bucket.app.id
}}
"""
    done = completed(library, before, code)
    added = {block.address: block.text for block in hcl.blocks(done)}
    assert {"aws_s3_bucket_policy.app", "aws_s3_bucket_server_side_encryption_configuration.app"} <= added.keys()
    assert "aws_s3_bucket_public_access_block.app" not in done
    assert "[aws_s3_bucket_public_access_block.shut]" in added["aws_s3_bucket_policy.app"]
    assert "aws_s3_bucket_policy.mine" not in added
    assert completed(library, before, done) == done


def test_what_an_example_looks_up_comes_along(library: Library) -> None:
    text = library.examples.of("aws_lightsail_instance", "shop")
    alone = "\n\n".join(block.text for block in hcl.blocks(text) if block.kind == "resource")
    other = alone.replace("zones.available", "zones.near")
    for code, label in ((alone, "available"), (other, "near")):
        done = with_lookups(library, code)
        assert f'data "aws_availability_zones" "{label}"' in done and with_lookups(library, done) == done
    assert with_lookups(library, 'x = "data.aws_vpc.main.id"') == 'x = "data.aws_vpc.main.id"'


def test_a_database_name_of_an_example_has_no_dash(library: Library) -> None:
    assert '"sales_reports"' in library.examples.of("aws_redshift_cluster", "sales_reports")


def test_what_a_tested_example_dropped_is_named(spec: IntentSpec) -> None:
    extra = Extra(type="aws_codebuild_project", name="builds", asked="a build project")
    more = "\n\n  secondary_sources {\n  }\n\n  queued_timeout = 1"
    first = f'resource "aws_codebuild_project" "builds" {{\n  name = "a"{more}\n}}\n'
    last = 'resource "aws_codebuild_project" "builds" {\n  name = "a"\n}\n'
    reason = Reason(rule="valid", message="It did not validate")
    state = RunState(
        id="x",
        request="A build project with secondary sources",
        intent=spec.model_copy(update={"extras": (extra,)}),
        rounds=(
            Round(number=0, code="", accepted=True),
            Round(number=1, code=first, adds=(extra.address,), accepted=False, reasons=(reason,)),
            Round(number=2, code=last, adds=(extra.address,), accepted=True),
        ),
        current=2,
    )
    assert [item.what for item in left_out(state)] == ["secondary_sources on aws_codebuild_project.builds"]


@pytest.mark.parametrize("wanted", ["10.0.0.0/24", "192.168.0.0/16", "172.16.0.0/20"])
def test_subnets_follow_a_network_that_the_model_moved_alone(library: Library, wanted: str) -> None:
    code = library.patterns.network()
    assert settled(code) == code
    alone = code.replace('"10.20.0.0/16"', f'"{wanted}"')
    assert impossible(alone) and impossible(settled(alone)) == []
    assert settled(alone).replace(wanted, "10.20.0.0/16").count("\n") == code.count("\n")
