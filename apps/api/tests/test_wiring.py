import pytest

from pulli import hcl
from pulli.intent import Extra, IntentSpec, Network, Sensitivity, Server
from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.stages.check import check
from pulli.stages.extend import completed, finished, with_lookups
from pulli.stages.notice import Beyond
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


@pytest.mark.sandbox
async def test_what_is_wired_plans_and_opens_nothing(docker: DockerSandbox, library: Library) -> None:
    code = built(library, BEHIND, "aws_lb", "aws_route53_zone")
    kinds = ("aws_batch_job_definition", "aws_batch_job_queue")
    code = built(library, NIGHTLY, *kinds, base=code)
    found = await validate(docker, "us-east-1", code, quiet)
    assert not found.problems and found.plan
    judged = await check(docker, library, library.default_benchmark, BASE, (), found.code, found.plan, quiet)
    assert not [item for item in judged.newcomer_results if item.state == "open"] and not judged.judged.losses
