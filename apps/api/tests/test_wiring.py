import pytest

from pulli import hcl
from pulli.intent import Extra, IntentSpec, Network, Sensitivity, Server
from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.stages.check import check
from pulli.stages.extend import as_tested, completed, finished, with_lookups
from pulli.stages.notice import Beyond
from pulli.stages.phrases import kinds_said, settings_said
from pulli.stages.understand import with_free_names, with_more
from pulli.stages.validate import validate
from pulli.stages.wiring import when

BASE = IntentSpec(
    title="base",
    resources=(
        Network(name="main", purpose="network"),
        Server(name="web", purpose="web"),
        Server(name="app", purpose="app"),
    ),
    sensitivity=Sensitivity.INTERNAL,
    region="us-east-1",
)


async def quiet(step: str, seconds: float) -> None:
    return None


def built(library: Library, request: str, *kinds: str, base: str | None = None) -> str:
    before = library.patterns.stack(BASE) if base is None else base
    plan = [block.address for block in hcl.blocks(before)]
    asked = Beyond(tuple(Extra(type=kind, name="web", asked="words") for kind in kinds))
    extras = with_free_names(library, [], plan, with_more(request, asked)).extras
    code = before
    for extra in extras:
        code = hcl.splice(code, library.examples.of(extra.type, extra.name, plan))
    code = finished(completed(library, before, code), extras, request, before)
    return with_lookups(library, code)


BEHIND = "Two servers behind a load balancer with a domain in Route 53"


def test_servers_are_tied_to_their_load_balancer(library: Library) -> None:
    code = built(library, BEHIND, "aws_lb", "aws_route53_zone")
    here = {block.address: " ".join(block.text.split()) for block in hcl.blocks(code)}
    assert "target_id = aws_instance.app.id" in here["aws_lb_target_group_attachment.web_lb_app"]
    assert "target_id = aws_instance.web.id" in here["aws_lb_target_group_attachment.web_lb_web"]
    assert "[aws_security_group.web_lb.id]" in here["aws_lb.web_lb"]
    assert "aws_vpc.main.cidr_block" in here["aws_vpc_security_group_ingress_rule.web_lb_from_443"]
    rule = here["aws_vpc_security_group_ingress_rule.app_from_web_lb"]
    assert "= aws_security_group.app.id" in rule and "referenced_security_group_id = aws_security_group.web_lb" in rule
    assert "aws_vpc_security_group_egress_rule.web_lb" in here
    assert "aws_lb.web_lb.dns_name" in here["aws_route53_record.main"]


def test_two_servers_that_nobody_ties_stay_alone(library: Library) -> None:
    code = built(library, "A web server, an app server. A load balancer for the web", "aws_lb")
    assert "aws_lb_target_group_attachment" not in code


@pytest.mark.parametrize(
    ("request_", "wanted"),
    [
        ("Clean the files nightly", "cron(0 2 * * ? *)"),
        ("Run it every day at 6:30 pm", "cron(30 18 * * ? *)"),
        ("Run it every 5 minutes", "rate(5 minutes)"),
        ("A report every hour", "rate(1 hour)"),
        ("A report every week", "cron(0 2 ? * MON *)"),
        ("A mail every morning", "cron(0 6 * * ? *)"),
        ("Clean files that are older than 2 weeks every night", "cron(0 2 * * ? *)"),
    ],
)
def test_the_time_is_the_one_that_was_said(request_: str, wanted: str) -> None:
    assert when(request_) == wanted


NIGHTLY = "A nightly job that runs a container with AWS Batch"


def test_a_nightly_job_gets_a_schedule_that_starts_it(library: Library) -> None:
    code = built(library, NIGHTLY, "aws_batch_job_definition", "aws_batch_job_queue", base="")
    here = {block.address: " ".join(block.text.split()) for block in hcl.blocks(code)}
    schedule = here["aws_scheduler_schedule.schedule"]
    assert "scheduler:::aws-sdk:batch:submitJob" in schedule
    assert "JobQueue = aws_batch_job_queue.web_queue.arn" in schedule
    assert "batch:SubmitJob" in here["aws_iam_role_policy.schedule"] and "aws_sqs_queue" not in code
    assert "ecs-tasks" in here["aws_iam_role.web"] and "batch.amazonaws" in here["aws_iam_role.web_queue"]


def test_a_function_that_runs_every_hour_is_called_by_its_schedule(library: Library) -> None:
    code = built(library, "A function that runs every hour", "aws_lambda_function", base="")
    here = {block.address: " ".join(block.text.split()) for block in hcl.blocks(code)}
    assert "arn = aws_lambda_function.web.arn" in here["aws_scheduler_schedule.schedule"]
    assert '"rate(1 hour)"' in here["aws_scheduler_schedule.schedule"]
    assert "lambda:InvokeFunction" in here["aws_iam_role_policy.schedule"]
    assert "schedule" not in built(library, "A function", "aws_lambda_function", base="")


def test_a_part_gets_a_role_of_its_own_and_the_rights_with_it(library: Library) -> None:
    before = library.patterns.stack(BASE)
    server = """resource "aws_transfer_server" "files" {
  logging_role = aws_iam_role.web.arn
}
"""
    code = completed(library, before, hcl.splice(before, server))
    here = {block.address: block.text for block in hcl.blocks(code)}
    assert "aws_iam_role.files.arn" in here["aws_transfer_server.files"]
    assert "transfer.amazonaws.com" in here["aws_iam_role.files"]
    assert "AWSTransferLoggingAccess" in here["aws_iam_role_policy_attachment.files"]


def test_what_a_part_waits_for_belongs_to_it(library: Library) -> None:
    place = """resource "aws_batch_compute_environment" "jobs" {
  name = "jobs"
  type = "MANAGED"
  service_role = aws_iam_role.queue.arn
  depends_on = [aws_iam_role_policy_attachment.queue]
}
"""
    here = {block.address: block.text for block in hcl.blocks(completed(library, "", place))}
    assert "aws_iam_role.queue.name" in here["aws_iam_role_policy_attachment.queue"]
    assert [name for name in here if "aws_iam_role." in name] == ["aws_iam_role.queue"]
    assert "batch.amazonaws.com" in here["aws_iam_role.queue"]


def test_a_bucket_keeps_versions_when_a_part_needs_them(library: Library) -> None:
    before = 'resource "aws_s3_bucket" "dags" {\n}\n'
    lock = 'resource "aws_s3_bucket_object_lock_configuration" "dags" {\n  bucket = aws_s3_bucket.dags.id\n}\n'
    assert 'resource "aws_s3_bucket_versioning"' in completed(library, before, before + lock)


def test_an_alarm_watches_the_server_and_sends_the_mail(library: Library) -> None:
    request = "Send an email when the CPU of our server is above 90 percent"
    kinds = [kind for kind, _ in kinds_said(request)]
    assert kinds == ["aws_cloudwatch_metric_alarm", "aws_sns_topic"]
    assert [item.value for item in settings_said(request, [f"{kinds[0]}.main"])] == ["90"]
    only = BASE.model_copy(update={"resources": BASE.resources[:2]})
    code = built(library, request, *kinds, base=library.patterns.stack(only))
    here = {block.address: " ".join(block.text.split()) for block in hcl.blocks(code)}
    alarm = here["aws_cloudwatch_metric_alarm.web"]
    assert "InstanceId = aws_instance.web.id" in alarm and "alarm_actions = [aws_sns_topic.web.arn]" in alarm
    assert "aws_kms_key.web_key.id" in here["aws_sns_topic.web"]
    assert "cloudwatch.amazonaws.com" in here["aws_kms_key.web_key"]


def test_a_glue_job_may_use_the_bucket(library: Library) -> None:
    code = built(library, "A Glue job for the files", "aws_glue_job", base="")
    rights = next(block.text for block in hcl.blocks(code) if block.address == "aws_iam_role_policy.web_files")
    assert "s3:ListBucket" in rights and "s3:PutObject" in rights


def test_settings_that_nobody_asked_for_are_dropped(library: Library) -> None:
    code = """resource "aws_apprunner_service" "site" {
  service_name = "site"
  observability_configuration {
    observability_enabled = true
  }
  source_configuration {
    auto_deployments_enabled = false
  }
}
"""
    found = as_tested(library, "", code, (), "Run my container on App Runner")
    assert "observability" not in found and "source_configuration" in found
    assert "observability" in as_tested(library, "", code, (), "App Runner with observability")


def test_a_setting_that_a_value_names_stays(library: Library) -> None:
    code = """resource "aws_lightsail_instance" "site" {
  name              = "site"
  availability_zone = "us-east-1a"
  blueprint_id      = "amazon_linux_2023"
  bundle_id         = "nano_3_0"
  add_on {
    type          = "AutoSnapshot"
    snapshot_time = "02:00"
    status        = "Enabled"
  }
}
"""
    assert "AutoSnapshot" in as_tested(library, "", code, (), "A Lightsail server with auto snapshots")
    assert "AutoSnapshot" not in as_tested(library, "", code, (), "A Lightsail server")


@pytest.mark.sandbox
async def test_what_is_wired_plans_and_opens_nothing(docker: DockerSandbox, library: Library) -> None:
    code = built(library, BEHIND, "aws_lb", "aws_route53_zone")
    kinds = ("aws_batch_job_definition", "aws_batch_job_queue")
    code = built(library, NIGHTLY, *kinds, base=code)
    code = built(library, "A Glue job", "aws_glue_job", "aws_cloudwatch_metric_alarm", "aws_sns_topic", base=code)
    found = await validate(docker, "us-east-1", code, quiet)
    assert not found.problems and found.plan
    judged = await check(docker, library, library.default_benchmark, BASE, (), found.code, found.plan, quiet)
    assert not [item for item in judged.newcomer_results if item.state == "open"] and not judged.judged.losses


def test_the_role_of_a_policy_comes_from_the_same_example(library: Library) -> None:
    code = built(
        library, "Move our old database with DMS", "aws_dms_replication_instance", base=library.patterns.network()
    )
    policy = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_iam_role_policy_attachment")
    role = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_iam_role" and "dms." in block.text)
    assert hcl.mentions(policy, role.address) and '"dms-vpc-role"' in role.text


OPEN = """resource "aws_security_group" "web" {
  name_prefix = "web-"
  vpc_id      = aws_vpc.main.id
}

resource "aws_lb" "web" {
  internal        = false
  security_groups = [aws_security_group.web.id]
  subnets         = [aws_subnet.main_public.id]
}

resource "aws_lb_target_group" "web" {
  port     = 80
  protocol = "HTTP"
  vpc_id   = aws_vpc.main.id
}

resource "aws_lb_listener" "web" {
  load_balancer_arn = aws_lb.web.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
}
"""


def test_a_public_website_gets_two_zones_https_and_a_door(library: Library) -> None:
    before, request = library.patterns.network(), "A public website behind a load balancer"
    wish = Extra(type="aws_lb", name="web", asked="load balancer")
    written = as_tested(library, before, hcl.splice(before, OPEN), [wish], request)
    code = finished(completed(library, before, written), [wish], request, before)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    assert "aws_subnet.main_public.id, aws_subnet.main_public_b.id" in blocks["aws_lb.web"]
    assert ".names[1]" in blocks["aws_subnet.main_public_b"]
    assert "aws_route_table.main_public.id" in blocks["aws_route_table_association.main_public_b"]
    ranges = [line for text in blocks.values() for line in text.split("\n") if line[:13] == "  cidr_block "]
    assert len(ranges) == len(set(ranges))
    assert '"HTTPS"' in blocks["aws_lb_listener.web"] and "aws_acm_certificate.web" in blocks
    assert '"0.0.0.0/0"' in blocks["aws_vpc_security_group_ingress_rule.web_from_443"]
    plain = "A public website on port 80 behind a load balancer"
    assert '"HTTP"' in as_tested(library, before, hcl.splice(before, OPEN), [wish], plain)


@pytest.mark.parametrize(
    ("request_text", "fed"),
    [
        ("A queue that a Lambda function reads", True),
        ("A Lambda function that processes messages from an SQS queue", True),
        ("A Lambda function that reads a bucket and sends to a queue", False),
        ("A queue and a Lambda function", False),
    ],
)
def test_a_function_that_reads_a_queue_is_called_by_it(request_text: str, fed: bool) -> None:
    both = (Extra(type=kind, name="jobs", asked="x") for kind in ("aws_sqs_queue", "aws_lambda_function"))
    kinds = {item.type for item in with_more(request_text, Beyond(tuple(both))).extras}
    assert ("aws_lambda_event_source_mapping" in kinds) is fed


def test_a_function_that_fails_is_reported_and_may_read_its_queue(library: Library) -> None:
    request = "A queue that a Lambda function reads, and a topic that tells us about failures"
    assert ("aws_cloudwatch_metric_alarm", "tells about failures") in kinds_said(request)
    kinds = ("aws_sqs_queue", "aws_lambda_function", "aws_sns_topic", "aws_cloudwatch_metric_alarm")
    extras = with_more(request, Beyond(tuple(Extra(type=kind, name="jobs", asked="x") for kind in kinds))).extras
    settings = settings_said(request, [extra.address for extra in extras])
    code = ""
    for extra in extras:
        code = hcl.splice(code, library.examples.of(extra.type, extra.name, []))
    code = finished(completed(library, "", code), (*extras, *settings), request)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    alarm = blocks["aws_cloudwatch_metric_alarm.jobs"]
    assert '"Errors"' in alarm and "FunctionName = aws_lambda_function.jobs.function_name" in alarm
    assert "[aws_sns_topic.jobs.arn]" in alarm
    rights = blocks["aws_iam_role_policy.jobs_may"]
    assert "sqs:ReceiveMessage" in rights and "Resource = aws_sqs_queue.jobs.arn" in rights
    assert "sqs:SendMessage" not in rights


def test_a_size_that_nobody_asked_for_is_the_tested_one(library: Library) -> None:
    code = library.examples.of("aws_redshift_cluster", "reports")
    other = code.replace('"ra3.large"', '"dc2.large"').replace('"single-node"', '"multi-node"')
    assert as_tested(library, "", other, [], "A data warehouse") == code
    assert '"dc2.large"' in as_tested(library, "", other, [], "A data warehouse with dc2.large nodes")


def test_a_data_warehouse_can_be_reached_from_the_network(library: Library) -> None:
    code = built(library, "A data warehouse", "aws_redshift_cluster", base=library.patterns.network())
    rule = next(block for block in hcl.blocks(code) if block.address.endswith("_from_network"))
    assert "5439" in rule.text and "aws_vpc.main.cidr_block" in rule.text


def test_a_part_does_not_take_a_role_that_serves_something_else(library: Library) -> None:
    pods = library.examples.of("aws_iam_role", "shop").replace("appsync.amazonaws.com", "pods.eks.amazonaws.com")
    cluster = library.examples.of("aws_eks_cluster", "shop")
    alone = next(block.text for block in hcl.blocks(cluster) if block.labels[0] == "aws_eks_cluster")
    before = library.patterns.network()
    code = completed(library, before, hcl.splice(before, f"{pods}\n\n{alone}"))
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    assert "aws_iam_role.shop_cluster.arn" in blocks["aws_eks_cluster.shop"]
    assert '"eks.amazonaws.com"' in blocks["aws_iam_role.shop_cluster"]
    assert "AmazonEKSClusterPolicy" in blocks["aws_iam_role_policy_attachment.shop_cluster"]


def test_names_that_the_model_adds_do_not_stop_a_run(library: Library) -> None:
    before = library.patterns.stack(BASE)
    answer = (
        library.examples.of("aws_lambda_function", "web", ())
        + """
locals {
  name = aws_lambda_function.web.function_name
}
"""
    )
    code = as_tested(library, before, hcl.splice(before, answer), (), "A function")
    code = finished(completed(library, before, code), (), "A function", before)
    assert {"aws_lambda_function.web", "locals"} <= {block.address for block in hcl.blocks(code)}


def test_a_database_may_have_the_name_of_its_network(library: Library) -> None:
    text = library.patterns.database("main", "main")
    assert "aws_vpc.main.id" in text and "aws_subnet.main_private_a.id" in text and "main_net" not in text
