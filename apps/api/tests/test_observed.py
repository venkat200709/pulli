from typing import Any

from pulli.intent import IntentSpec
from pulli.jobs import losses
from pulli.observed import observe
from tests.builders import bucket, intent, plan, resource
from tests.test_jobs import INTERNET, NETWORK, allow, group, policy, rule

Item = dict[str, Any]
SPEC = intent().model_copy(update={"resources": (), "declared": ("aws_s3_bucket.logs",)})


def shop(*more: Item) -> list[Item]:
    return [
        resource("aws_vpc.main", cidr_block=NETWORK),
        resource("aws_instance.web", vpc_security_group_ids=["sg-web"], associate_public_ip_address=False),
        resource("aws_db_instance.orders", engine="postgres", port=5432, vpc_security_group_ids=["sg-orders"]),
        group("web"),
        group("orders"),
        *more,
    ]


def lost(before: list[Item], after: list[Item], spec: IntentSpec = SPEC) -> list[str]:
    return [loss.message for loss in losses(spec, plan(*after), (), observe(plan(*before)))]


def test_what_the_code_does_is_what_a_repair_must_keep() -> None:
    way_in = rule("a", "orders", 5432, referenced_security_group_id="sg-web")
    before = shop(way_in)
    kinds = [(duty.address, duty.job.kind) for duty in observe(plan(*before)).duties]
    assert kinds == [
        ("aws_instance.web", "stays_inside"),
        ("aws_db_instance.orders", "runs_engine"),
        ("aws_db_instance.orders", "reached_by_servers"),
        ("aws_db_instance.orders", "reached_from_network"),
    ]
    assert lost(before, before) == []
    gone = lost(before, shop())
    assert "aws_vpc_security_group_ingress_rule.a is missing" in gone
    assert any("accept connections on port 5432 from aws_instance.web" in item for item in gone)


def test_a_fault_of_the_first_draft_is_not_something_to_keep() -> None:
    opened = shop(rule("a", "orders", 5432, cidr_ipv4=INTERNET))
    assert "reached_from_network" not in {duty.job.kind for duty in observe(plan(*opened)).duties}


def test_an_account_in_the_submitted_code_is_known_but_a_new_one_is_not() -> None:
    def shared(account: str) -> list[Item]:
        written = policy(allow({"AWS": f"arn:aws:iam::{account}:root"}, "s3:GetObject"))
        return [bucket("logs"), resource("aws_s3_bucket_policy.logs", bucket="logs", policy=written)]

    assert lost(shared("111122223333"), shared("111122223333")) == []
    [found] = lost(shared("111122223333"), shared("999999999999"))
    assert "999999999999" in found


def test_everything_that_was_counted_stays_counted() -> None:
    two = [{**bucket("logs"), "address": f"aws_s3_bucket.logs[{at}]"} for at in range(2)]
    assert lost(two, two[:1]) == ["aws_s3_bucket.logs[1] is missing"]
