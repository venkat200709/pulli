from typing import Any

import pytest

from pulli.atlas import atlas
from pulli.rights import MANAGED
from tests.builders import bucket, dot, key, key_arn, plan, resource
from tests.test_jobs import INTERNET, NETWORK, group, policy, rule

Item = dict[str, Any]
ANYONE = "s3-no-public-principal@aws_s3_bucket.files"


def shop(*more: Item, public: bool = True) -> list[Item]:
    rights = {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": "arn:aws:s3:::files/*"}
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn("files")}]}
    return [
        resource("aws_vpc.main", cidr_block=NETWORK),
        resource("aws_subnet.a", vpc_id="aws_vpc.main"),
        resource("aws_internet_gateway.a", vpc_id="aws_vpc.main"),
        resource("aws_route_table.a", route=[{"cidr_block": INTERNET, "gateway_id": "aws_internet_gateway.a"}]),
        resource("aws_route_table_association.a", subnet_id="aws_subnet.a", route_table_id="aws_route_table.a"),
        resource("aws_db_subnet_group.orders", name="orders", subnet_ids=["aws_subnet.a"]),
        resource("aws_iam_role.web", name="web"),
        resource("aws_iam_instance_profile.web", name="web", role="web"),
        resource("aws_iam_role_policy.web", role="web", policy=policy(rights)),
        resource(
            "aws_instance.web",
            vpc_security_group_ids=["sg-web"],
            subnet_id="aws_subnet.a",
            associate_public_ip_address=public,
            iam_instance_profile="web",
        ),
        resource("aws_db_instance.orders", vpc_security_group_ids=["sg-orders"], db_subnet_group_name="orders"),
        group("web"),
        group("orders"),
        rule("https", "web", 443, cidr_ipv4=INTERNET),
        rule("sql", "orders", 5432, referenced_security_group_id="sg-web"),
        bucket("files", arn="arn:aws:s3:::files"),
        key("files"),
        resource("aws_s3_bucket_server_side_encryption_configuration.files", bucket="files", rule=[encryption]),
        *more,
    ]


def test_the_map_shows_what_the_stack_is_about_and_folds_the_rest_away() -> None:
    drawn = atlas(plan(*shop()), ())
    places = {place.address: place for place in drawn.places}
    assert set(places) == {
        "aws_vpc.main",
        "aws_instance.web",
        "aws_db_instance.orders",
        "aws_s3_bucket.files",
        "aws_kms_key.files",
    }
    assert places["aws_db_instance.orders"].network == places["aws_instance.web"].network == "aws_vpc.main"
    assert {"aws_iam_role.web", "aws_security_group.web"} <= set(places["aws_instance.web"].parts)
    folded = [part for place in drawn.places for part in place.parts]
    assert len(folded) + len(places) == len(shop())


def test_every_way_from_the_internet_to_stored_data_is_found() -> None:
    drawn = atlas(plan(*shop()), ())
    ways = {(way.source, way.target): way.says for way in drawn.ways}
    assert ways == {
        ("internet", "aws_instance.web"): "port 443",
        ("aws_instance.web", "aws_db_instance.orders"): "port 5432",
        ("aws_instance.web", "aws_s3_bucket.files"): "reads and writes",
        ("aws_s3_bucket.files", "aws_kms_key.files"): "encrypted with",
    }
    assert set(drawn.exposed) == {
        ("internet", "aws_instance.web", "aws_db_instance.orders"),
        ("internet", "aws_instance.web", "aws_s3_bucket.files"),
    }


def _with_rights(given: Item) -> list[Item]:
    return [given if item["address"] == "aws_iam_role_policy.web" else item for item in shop()]


@pytest.mark.parametrize(
    ("given", "says"),
    [
        (
            resource("aws_iam_role_policy_attachment.web", role="web", policy_arn=f"{MANAGED}AmazonS3FullAccess"),
            "reads and writes",
        ),
        (
            resource("aws_iam_role_policy_attachment.web", role="web", policy_arn=f"{MANAGED}AmazonS3ReadOnlyAccess"),
            "reads",
        ),
        (
            resource(
                "aws_iam_role_policy.web",
                role="web",
                policy=policy(
                    {
                        "Effect": "Allow",
                        "Action": "s3:GetObject",
                        "Resource": "*",
                        "Condition": {"Bool": {"aws:SecureTransport": "true"}},
                    }
                ),
            ),
            "reads",
        ),
        (
            resource(
                "aws_iam_role_policy.web",
                role="web",
                policy=policy({"Effect": "Allow", "NotAction": "iam:*", "Resource": "*"}),
            ),
            "reads and writes",
        ),
        (
            resource(
                "aws_iam_role_policy_attachment.web", role="web", policy_arn=f"{MANAGED}AmazonSSMManagedInstanceCore"
            ),
            None,
        ),
    ],
)
def test_the_map_shows_every_right_that_could_be_used(given: Item, says: str | None) -> None:
    drawn = atlas(plan(*_with_rights(given)), ())
    found = {way.says for way in drawn.ways if way.target == "aws_s3_bucket.files"}
    assert found == ({says} if says else set())
    assert (("internet", "aws_instance.web", "aws_s3_bucket.files") in drawn.exposed) == bool(says)


def test_a_server_without_an_address_leaves_no_way_in() -> None:
    assert atlas(plan(*shop(public=False)), ()).exposed == ()


def test_a_bucket_that_anyone_can_read_is_reached_directly() -> None:
    drawn = atlas(plan(bucket("files")), (dot(ANYONE, "open"),))
    assert drawn.exposed == (("internet", "aws_s3_bucket.files"),)
    assert (drawn.places[0].open, drawn.places[0].holds) == (1, 0)
    assert atlas(plan(bucket("files")), (dot(ANYONE, "holds"),)).exposed == ()


def test_a_public_database_is_reached_directly() -> None:
    door = rule("x", "orders", 5432, cidr_ipv4=INTERNET)
    data = resource("aws_db_instance.orders", publicly_accessible=True, vpc_security_group_ids=["sg-orders"])
    assert atlas(plan(data, group("orders"), door), ()).exposed == (("internet", "aws_db_instance.orders"),)


def test_a_firewall_open_to_everyone_is_named_even_when_nothing_leads_there() -> None:
    hidden = resource("aws_db_instance.orders", publicly_accessible=False, vpc_security_group_ids=["sg-orders"])
    door = rule("all", "orders", 5432, cidr_ipv4=INTERNET)
    drawn = atlas(plan(hidden, group("orders"), door), ())
    assert drawn.exposed == ()
    assert [(way.target, way.says) for way in drawn.ajar] == [("aws_db_instance.orders", "port 5432")]
    assert atlas(plan(*shop()), ()).ajar == ()


def test_a_firewall_without_limits_says_every_port() -> None:
    server = resource("aws_instance.web", vpc_security_group_ids=["sg-web"], associate_public_ip_address=False)
    door = resource(
        "aws_vpc_security_group_ingress_rule.all", security_group_id="sg-web", ip_protocol="-1", cidr_ipv4=INTERNET
    )
    assert [way.says for way in atlas(plan(server, group("web"), door), ()).ajar] == ["every port"]


def test_checks_on_folded_resources_count_for_their_owner() -> None:
    checks = (dot("ec2-x@aws_security_group.web", "open"), dot("kms-rotate-keys@aws_kms_key.files", "holds"))
    places = {place.address: place for place in atlas(plan(*shop()), checks).places}
    assert places["aws_instance.web"].open == 1
    assert places["aws_kms_key.files"].holds == 1


def test_a_service_that_pulli_does_not_know_is_still_on_the_map() -> None:
    drawn = atlas(plan(resource("aws_sqs_queue.jobs"), resource("aws_sqs_queue_policy.jobs", queue_url="jobs")), ())
    assert drawn.places[0].address == "aws_sqs_queue.jobs"


def test_services_whose_ways_cannot_be_read_are_named() -> None:
    drawn = atlas(plan(bucket("files"), resource("aws_lb.front"), resource("aws_sqs_queue.jobs")), ())
    assert drawn.exposed == ()
    assert drawn.unread == ("aws_lb.front",)
    assert atlas(plan(*shop()), ()).unread == ()


def test_a_bucket_that_names_the_role_of_a_server_is_reached_by_it() -> None:
    arn = "arn:aws:iam::000000000000:role/web"
    lets_in = policy(
        {"Effect": "Allow", "Principal": {"AWS": arn}, "Action": "s3:Get*", "Resource": "arn:aws:s3:::files/*"}
    )
    stack = [
        {**item, "values": {**item["values"], "arn": arn}} if item["address"] == "aws_iam_role.web" else item
        for item in shop()
        if item["address"] != "aws_iam_role_policy.web"
    ]
    drawn = atlas(plan(*stack, resource("aws_s3_bucket_policy.files", bucket="files", policy=lets_in)), ())
    assert ("aws_instance.web", "reads") in {(way.source, way.says) for way in drawn.ways}
