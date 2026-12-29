import json
from typing import Any

import pytest

from pulli import rights
from pulli.benchmark.needs import Door, Need, demands, missing
from pulli.benchmark.words import SAID
from tests.builders import bucket, plan, resource

EVERYONE = {"protocol": "tcp", "from_port": 443, "to_port": 443, "cidr_blocks": ["0.0.0.0/0"]}


def policy(*actions: str, effect: str = "Allow", target: str = "*") -> str:
    return json.dumps({"Statement": [{"Effect": effect, "Action": list(actions), "Resource": target}]})


def unmet(built: dict[str, Any], *needs: Need) -> list[tuple[str, ...]]:
    return [item.unmet for item in missing(built, needs)]


def test_a_resource_that_is_not_there_is_missing() -> None:
    assert unmet(plan(), Need(kind="aws_s3_bucket")) == [("exists",)]


def test_a_name_the_model_chose_does_not_matter() -> None:
    assert unmet(plan(bucket("anything_at_all")), Need(kind="aws_s3_bucket")) == []


def test_two_needs_cannot_be_met_by_one_resource() -> None:
    need = Need(kind="aws_s3_bucket")
    assert unmet(plan(bucket()), need, need) == [("exists",)]


def test_each_need_gets_the_resource_that_fits_it_best() -> None:
    kept = resource("aws_s3_bucket_versioning.b", bucket="b", versioning_configuration=[{"status": "Enabled"}])
    built = plan(bucket("a"), bucket("b"), kept)
    assert unmet(built, Need(kind="aws_s3_bucket", keeps_versions=True), Need(kind="aws_s3_bucket")) == []


def test_a_setting_is_compared_with_the_plan() -> None:
    server = resource("aws_instance.web", instance_type="t3.micro", monitoring=True)
    assert unmet(plan(server), Need(kind="aws_instance", has={"instance_type": "t3.micro", "monitoring": True})) == []
    assert unmet(plan(server), Need(kind="aws_instance", has={"instance_type": "t3.small"})) == [("settings",)]


def web(group: dict[str, Any], **values: Any) -> dict[str, Any]:
    return plan(
        resource("aws_security_group.web", **group),
        resource("aws_instance.web", vpc_security_group_ids=["aws_security_group.web"], **values),
    )


@pytest.mark.parametrize(
    ("group", "values", "expected"),
    [
        ({"ingress": [EVERYONE]}, {"associate_public_ip_address": True}, []),
        ({"ingress": [EVERYONE]}, {"associate_public_ip_address": False}, [("serves_web",)]),
        ({"ingress": []}, {"associate_public_ip_address": True}, [("serves_web",)]),
    ],
)
def test_a_web_server_needs_an_open_door_and_an_address(
    group: dict[str, Any], values: dict[str, Any], expected: list[tuple[str, ...]]
) -> None:
    assert unmet(web(group, **values), Need(kind="aws_instance", serves_web="https")) == expected


def test_a_server_with_an_open_door_and_an_address_does_not_stay_inside() -> None:
    need = Need(kind="aws_instance", stays_inside=True)
    assert unmet(web({"ingress": [EVERYONE]}, associate_public_ip_address=True), need) == [("stays_inside",)]
    assert unmet(web({"ingress": []}, associate_public_ip_address=True), need) == []


def test_a_group_that_lets_in_one_range_lets_in_nothing_else() -> None:
    need = Need(kind="aws_security_group", only_lets_in=Door(port=5432, range="10.0.0.0/8"))
    one = {"protocol": "tcp", "from_port": 5432, "to_port": 5432, "cidr_blocks": ["10.0.0.0/8"]}
    assert unmet(plan(resource("aws_security_group.a", ingress=[one])), need) == []
    assert unmet(plan(resource("aws_security_group.a", ingress=[one, EVERYONE])), need) == [("only_lets_in",)]


def role_with(text: str) -> dict[str, Any]:
    return plan(
        resource("aws_iam_role.app", assume_role_policy="{}"),
        resource("aws_iam_role_policy.app", role="aws_iam_role.app", policy=text),
    )


def test_rights_are_read_from_the_policy_and_not_from_its_name() -> None:
    need = Need(kind="aws_iam_role", may=("s3:GetObject",), may_not=("s3:DeleteObject",))
    assert unmet(role_with(policy("s3:Get*")), need) == []
    assert unmet(role_with(policy("s3:*")), need) == [("rights",)]
    assert unmet(role_with(policy("s3:PutObject")), need) == [("rights",)]


def test_trust_in_a_provider_made_in_the_same_file_is_trust_in_its_address() -> None:
    provider = resource("aws_iam_openid_connect_provider.ci", url="https://ci.example.com", arn="arn:aws:iam::0:oidc")
    trust = {"Effect": "Allow", "Principal": {"Federated": "arn:aws:iam::0:oidc"}, "Condition": {}}
    trust["Condition"] = {"StringLike": {"ci.example.com:sub": "repo:acme/website:*"}}
    built = plan(provider, resource("aws_iam_role.ci", assume_role_policy=json.dumps({"Statement": [trust]})))
    need = Need(kind="aws_iam_role", trusts="ci.example.com")
    assert unmet(built, need) == []
    assert unmet(built, need.model_copy(update={"only_from": "repo:acme/website"})) == []
    assert unmet(built, need.model_copy(update={"only_from": "repo:acme/other"})) == [("trusts",)]
    assert unmet(built, need.model_copy(update={"trusts": "other.example.com"})) == [("trusts",)]


def test_one_policy_attached_to_many_roles_counts_for_each_of_them() -> None:
    built = plan(
        resource("aws_iam_role.app"),
        resource("aws_iam_policy.read", policy=policy("s3:GetObject"), arn="arn:aws:iam::000000000000:policy/read"),
        resource(
            "aws_iam_policy_attachment.all",
            roles=["aws_iam_role.app"],
            policy_arn="arn:aws:iam::000000000000:policy/read",
        ),
    )
    assert [item["Action"] for item in rights.granted_to(built, "aws_iam_role.app")] == [["s3:GetObject"]]


def test_a_network_is_counted_by_its_routes() -> None:
    need = Need(kind="aws_vpc", public_subnets=1, private_subnets=1, zones=2)
    built = [
        resource("aws_vpc.main"),
        resource("aws_subnet.a", vpc_id="aws_vpc.main", availability_zone="us-east-1a"),
        resource("aws_subnet.b", vpc_id="aws_vpc.main", availability_zone="us-east-1b"),
        resource("aws_internet_gateway.out", vpc_id="aws_vpc.main"),
        resource("aws_route_table.out", route=[{"gateway_id": "aws_internet_gateway.out"}]),
    ]
    joined = resource("aws_route_table_association.a", subnet_id="aws_subnet.a", route_table_id="aws_route_table.out")
    assert unmet(plan(*built, joined), need) == []
    assert unmet(plan(*built), need) == [("network",)]


def test_everything_that_can_be_missing_has_words() -> None:
    assert {name for name, *_ in demands(plan(), "", Need(kind="aws_s3_bucket"))} | {"exists"} == set(SAID)
