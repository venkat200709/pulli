import json
from typing import Any

import pytest

from pulli.intent import (
    Bucket,
    Database,
    Folder,
    Group,
    IntentSpec,
    Network,
    Port,
    Required,
    Role,
    Sensitivity,
    Server,
    Trail,
)
from pulli.jobs import keys_from_outside, losses
from pulli.reach import Opening
from tests.builders import bucket, finding, intent, key, key_arn, plan, resource

Item = dict[str, Any]
INTERNET, NETWORK = "0.0.0.0/0", "10.20.0.0/16"


def private(*items: Item) -> list[Item]:
    checks = {"aws_s3_bucket": "pulli.s3_no_public_principal", "aws_kms_key": "pulli.kms_no_public_principal"}
    return [finding(checks[item["type"]], item["address"], tool="opa") for item in items if item["type"] in checks]


def missing(spec: IntentSpec, *items: Item) -> list[str]:
    return [loss.job for loss in losses(spec, plan(*items), private(*items))]


def policy(*statements: Item) -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": list(statements)})


def allow(principal: Item | str, *actions: str, **more: Any) -> Item:
    return {"Effect": "Allow", "Principal": principal, "Action": list(actions), "Resource": "*", **more}


def spec_of(*parts: Required) -> IntentSpec:
    return intent().model_copy(update={"resources": parts})


def test_a_deleted_bucket_is_a_loss() -> None:
    assert missing(intent("logs", "invoices"), bucket("logs")) == ["exists"]


def test_versions_must_be_on_for_the_right_bucket() -> None:
    spec = intent(keeps_versions=True)
    kind = "aws_s3_bucket_versioning"
    on, off = [{"status": "Enabled"}], [{"status": "Suspended"}]
    assert missing(spec, bucket(), resource(f"{kind}.a", bucket="logs", versioning_configuration=on)) == []
    assert missing(spec, bucket(), resource(f"{kind}.a", bucket="logs", versioning_configuration=off)) == [
        "keeps_versions"
    ]
    assert missing(spec, bucket(), resource(f"{kind}.a", bucket="other", versioning_configuration=on)) == [
        "keeps_versions"
    ]


def test_jobs_written_inside_the_bucket_block_count() -> None:
    rule = {"enabled": True, "expiration": [{"days": 30}], "prefix": "", "tags": None}
    whole = bucket(
        versioning=[{"enabled": True}],
        lifecycle_rule=[{**rule, "noncurrent_version_expiration": [{"days": 30}]}],
    )
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn()}]}
    whole["values"]["server_side_encryption_configuration"] = [{"rule": [encryption]}]
    spec = intent(keeps_versions=True, expires_after_days=30, sensitivity=Sensitivity.CONFIDENTIAL)
    assert missing(spec, whole, key()) == []
    part = bucket(versioning=[{"enabled": False}], lifecycle_rule=[{**rule, "tags": {"kind": "tmp"}}])
    assert missing(spec, part) == ["keeps_versions", "expires_everything", "own_key"]


def test_deletion_must_cover_every_object_after_the_right_number_of_days() -> None:
    def with_rule(**changes: object) -> list[str]:
        rule = {"status": "Enabled", "expiration": [{"days": 30}], "filter": [{"prefix": ""}], **changes}
        attached = resource("aws_s3_bucket_lifecycle_configuration.a", bucket="logs", rule=[rule])
        return missing(intent(expires_after_days=30), bucket(), attached)

    assert with_rule() == []
    assert with_rule(status="Disabled") == ["expires_after"]
    assert with_rule(expiration=[{"days": 31}]) == ["expires_after"]
    assert with_rule(filter=[{"prefix": "tmp/"}]) == ["expires_after"]


def test_deletion_of_a_bucket_with_versions_must_reach_the_old_ones() -> None:
    def with_old(**old: object) -> list[str]:
        rule = {"status": "Enabled", "expiration": [{"days": 30}], "noncurrent_version_expiration": [old]}
        kinds = ("aws_s3_bucket_versioning.a", "aws_s3_bucket_lifecycle_configuration.a")
        versions = resource(kinds[0], bucket="logs", versioning_configuration=[{"status": "Enabled"}])
        spec = intent(keeps_versions=True, expires_after_days=30)
        return missing(spec, bucket(), versions, resource(kinds[1], bucket="logs", rule=[rule]))

    assert with_old(noncurrent_days=30, newer_noncurrent_versions=None) == []
    assert with_old() == ["expires_everything"]
    assert with_old(noncurrent_days=90) == ["expires_everything"]
    assert with_old(noncurrent_days=30, newer_noncurrent_versions=3) == ["expires_everything"]


def test_confidential_data_needs_its_own_key() -> None:
    spec = intent(sensitivity=Sensitivity.CONFIDENTIAL)
    kind = "aws_s3_bucket_server_side_encryption_configuration"
    rule = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn()}]}
    encrypted = resource(f"{kind}.a", bucket="logs", rule=[rule])
    assert missing(spec, bucket(), encrypted, key()) == []
    assert missing(spec, bucket(), encrypted) == ["own_key"]
    assert missing(spec, bucket()) == ["own_key"]


def test_a_bucket_or_key_that_lets_anyone_in_is_not_private() -> None:
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn()}]}
    kind = "aws_s3_bucket_server_side_encryption_configuration.a"
    built = plan(bucket(), key(), resource(kind, bucket="logs", rule=[encryption]))
    good = private(bucket(), key())
    bad_key = [good[0], {**good[1], "result": "fail"}]
    assert losses(intent(), built, good) == ()
    assert [item.message for item in losses(intent(), built, bad_key)] == [
        "aws_s3_bucket.logs does not keep everyone on the internet out"
    ]
    assert [item.job for item in losses(intent(), built, good[1:])] == ["stays_private"]


def shared(who: str, key_action: str = "kms:Decrypt", **bucket_policy: Any) -> list[str]:
    named = {"AWS": f"arn:aws:iam::{who}:root"}
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn()}]}
    kms = key()
    kms["values"]["policy"] = policy(allow(named, key_action))
    return missing(
        spec_of(Bucket(name="logs", purpose="logs", read_by=("111122223333",))),
        bucket(),
        kms,
        resource("aws_s3_bucket_policy.a", bucket="logs", policy=policy(allow(named, "s3:Get*", **bucket_policy))),
        resource("aws_s3_bucket_server_side_encryption_configuration.a", bucket="logs", rule=[encryption]),
    )


def test_a_named_account_can_read_only_when_bucket_and_key_both_let_it() -> None:
    assert shared("111122223333") == []
    assert shared("444455556666") == ["shared_with", *["lets in AWS account 444455556666"] * 2]
    assert shared("111122223333", key_action="kms:Encrypt") == ["shared_with"]
    assert shared("111122223333", Effect="Deny") == ["shared_with"]


def test_a_bucket_for_access_logs_lets_s3_write_and_has_no_key() -> None:
    def with_logs(service: str, algorithm: str) -> list[str]:
        encryption = {"apply_server_side_encryption_by_default": [{"sse_algorithm": algorithm}]}
        written = policy(allow({"Service": service}, "s3:PutObject"))
        return missing(
            spec_of(Bucket(name="logs", purpose="logs", receives_access_logs=True)),
            bucket(),
            resource("aws_s3_bucket_policy.a", bucket="logs", policy=written),
            resource("aws_s3_bucket_server_side_encryption_configuration.a", bucket="logs", rule=[encryption]),
        )

    assert with_logs("logging.s3.amazonaws.com", "AES256") == []
    assert with_logs("logging.s3.amazonaws.com", "aws:kms") == ["receives_access_logs"]
    assert with_logs("cloudtrail.amazonaws.com", "AES256") == ["receives_access_logs"]


def group(name: str, **values: Any) -> Item:
    return resource(f"aws_security_group.{name}", **{**values, "id": f"sg-{name}"})


def rule(name: str, to: str, port: int, **values: Any) -> Item:
    given = {"ip_protocol": "tcp", "from_port": port, "to_port": port, **values}
    return resource(f"aws_vpc_security_group_ingress_rule.{name}", security_group_id=f"sg-{to}", **given)


def database(
    *rules: Item,
    engine: str = "postgres",
    servers: tuple[str, ...] = ("web",),
    reached_by: tuple[str, ...] | None = None,
) -> list[str]:
    parts = [Server(name=name, purpose="app") for name in servers]
    orders = Database(name="orders", purpose="orders", reached_by=reached_by)
    found = missing(
        spec_of(Network(name="main", purpose="net"), *parts, orders),
        resource("aws_vpc.main", cidr_block=NETWORK),
        *(
            resource(f"aws_instance.{name}", vpc_security_group_ids=[f"sg-{name}"], associate_public_ip_address=False)
            for name in servers
        ),
        *(group(name) for name in servers),
        group("orders"),
        resource("aws_db_instance.orders", engine=engine, vpc_security_group_ids=["sg-orders"]),
        *rules,
    )
    return found


@pytest.mark.parametrize(
    ("rules", "lost"),
    [
        ([rule("a", "orders", 5432, referenced_security_group_id="sg-web")], []),
        ([rule("a", "orders", 5432, referenced_security_group_id="sg-orders")], ["reached_by_servers"]),
        ([rule("a", "orders", 3306, referenced_security_group_id="sg-web")], ["reached_by_servers"]),
        ([rule("a", "web", 5432, referenced_security_group_id="sg-web")], ["reached_by_servers"]),
        ([], ["reached_by_servers"]),
        (
            [
                rule("a", "orders", 5432, referenced_security_group_id="sg-web"),
                rule("b", "orders", 5432, cidr_ipv4=INTERNET),
            ],
            ["reached_by_servers"],
        ),
    ],
)
def test_a_database_is_reached_by_its_servers_and_by_nobody_outside(rules: list[Item], lost: list[str]) -> None:
    assert database(*rules) == lost


def test_every_server_must_reach_the_database_on_the_right_engine() -> None:
    opened = rule("a", "orders", 5432, referenced_security_group_id="sg-web")
    assert database(opened, servers=("web", "jobs")) == ["reached_by_servers"]
    assert database(opened, engine="mysql") == ["runs_engine"]


def test_a_server_that_is_kept_out_must_not_reach_the_database() -> None:
    web, jobs = (rule(name, "orders", 5432, referenced_security_group_id=f"sg-{name}") for name in ("web", "jobs"))
    inside = rule("c", "orders", 5432, cidr_ipv4=NETWORK)

    def lost(*rules: Item) -> list[str]:
        return database(*rules, servers=("web", "jobs"), reached_by=("web",))

    assert lost(web) == []
    assert lost(jobs) == lost(web, jobs) == lost(web, inside) == ["reached_by_servers"]


def folder(**ingress: Any) -> list[str]:
    opened = {"protocol": "tcp", "from_port": 2049, "to_port": 2049, "cidr_blocks": [], "security_groups": []}
    return missing(
        spec_of(Network(name="main", purpose="net"), Folder(name="shared", purpose="files")),
        resource("aws_vpc.main", cidr_block=NETWORK),
        resource("aws_efs_file_system.shared"),
        resource("aws_efs_mount_target.a", file_system_id="aws_efs_file_system.shared", security_groups=["sg-shared"]),
        group("shared", ingress=[{**opened, **ingress}]),
    )


def test_a_folder_without_servers_is_reached_from_its_network_only() -> None:
    assert folder(cidr_blocks=[NETWORK]) == []
    assert folder(cidr_blocks=[NETWORK, INTERNET]) == ["reached_from_network"]
    assert folder(cidr_blocks=[NETWORK], to_port=111, from_port=111) == ["reached_from_network"]
    assert folder(ipv6_cidr_blocks=["::/0"]) == ["reached_from_network"]


def server(online: bool, *rules: Item, public: bool = True, gateway: str = "aws_internet_gateway.a") -> list[str]:
    return missing(
        spec_of(Network(name="main", purpose="net"), Server(name="web", purpose="shop", open_to_internet=online)),
        resource("aws_vpc.main", cidr_block=NETWORK),
        resource(
            "aws_instance.web",
            vpc_security_group_ids=["sg-web"],
            subnet_id="aws_subnet.a",
            associate_public_ip_address=public,
        ),
        group("web"),
        resource("aws_subnet.a"),
        resource("aws_internet_gateway.a"),
        resource("aws_route_table.a", route=[{"cidr_block": INTERNET, "gateway_id": gateway}]),
        resource("aws_route_table_association.a", subnet_id="aws_subnet.a", route_table_id="aws_route_table.a"),
        *rules,
    )


def test_a_web_server_needs_an_open_port_an_address_and_a_way_in() -> None:
    https = rule("a", "web", 443, cidr_ipv4=INTERNET)
    assert server(True, https) == []
    assert server(True, rule("a", "web", 443, cidr_ipv4=NETWORK)) == ["serves_web"]
    assert server(True, https, public=False) == ["serves_web"]
    assert server(True, https, gateway="nat-1") == ["serves_web"]


def test_another_port_counts_only_with_its_protocol() -> None:
    game = Port(protocol="udp", number=7000)
    network = Opening(protocol="udp", first=7000, last=7000, ranges=(), groups=())
    assert network.covers(game.number, game.protocol) and not network.covers(game.number)
    assert Opening(protocol="17", first=1, last=9000, ranges=(), groups=()).covers(7000, "udp")


def test_a_server_that_nobody_opened_has_no_way_in() -> None:
    assert server(False, public=False) == []
    assert server(False, public=True) == ["stays_inside"]
    assert server(False, rule("a", "web", 8080, cidr_ipv4=INTERNET), public=False) == ["stays_inside"]
    assert server(False, rule("a", "web", 8080, prefix_list_id="pl-1"), public=False) == ["stays_inside"]


def test_a_second_way_into_a_server_is_found() -> None:
    card = resource("aws_network_interface_attachment.a", instance_id="aws_instance.web")
    open_group = group("wide", ingress=[{"protocol": "-1", "cidr_blocks": [INTERNET]}])
    joined = resource(
        "aws_network_interface_sg_attachment.a",
        network_interface_id="aws_instance.web",
        security_group_id="sg-wide",
    )
    assert server(False, card, public=False) == ["stays_inside"]
    assert server(False, open_group, joined, public=False) == ["stays_inside"]


def test_a_server_without_a_subnet_may_get_a_public_address() -> None:
    spec = spec_of(Network(name="main", purpose="net"), Server(name="web", purpose="jobs"))
    network = resource("aws_vpc.main", cidr_block=NETWORK)
    assert missing(spec, network, resource("aws_instance.web")) == ["stays_inside"]
    assert missing(spec, network, resource("aws_instance.web", associate_public_ip_address=False)) == []


def trail(*actions: str, key_service: str = "cloudtrail.amazonaws.com") -> list[str]:
    kms = key("audit")
    kms["values"]["policy"] = policy(allow({"Service": key_service}, "kms:GenerateDataKey*"))
    written = policy(allow({"Service": "cloudtrail.amazonaws.com"}, *actions))
    return missing(
        spec_of(Trail(name="audit", purpose="calls")),
        resource("aws_cloudtrail.audit", s3_bucket_name="audit", kms_key_id=key_arn("audit")),
        bucket("audit"),
        kms,
        resource("aws_s3_bucket_policy.audit", bucket="audit", policy=written),
    )


def test_a_trail_needs_a_bucket_and_a_key_that_it_may_use() -> None:
    assert trail("s3:PutObject", "s3:GetBucketAcl") == []
    assert trail("s3:PutObject") == ["records_calls"]
    assert trail("s3:*", key_service="s3.amazonaws.com") == ["records_calls"]


def test_rights_can_be_inline_attached_or_managed_by_aws() -> None:
    allowed = policy({"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::a/*"})
    denied = policy({"Effect": "Deny", "Action": "s3:*", "Resource": "*"})
    role, readers = resource("aws_iam_role.app", name="app"), resource("aws_iam_group.readers", name="readers")
    own = resource("aws_iam_policy.a", arn="arn:aws:iam::000000000000:policy/a", policy=allowed)
    spec = spec_of(Role(name="app", purpose="app"))
    assert missing(spec, role) == ["grants_rights"]
    assert missing(spec, role, resource("aws_iam_role_policy.a", role="app", policy=denied)) == ["grants_rights"]
    assert missing(spec, role, resource("aws_iam_role_policy.a", role="app", policy=allowed)) == []
    joined = resource("aws_iam_role_policy_attachment.a", role="app", policy_arn=own["values"]["arn"])
    assert missing(spec, role, own, joined) == []
    by_aws = resource(
        "aws_iam_group_policy_attachment.a", group="readers", policy_arn="arn:aws:iam::aws:policy/ReadOnlyAccess"
    )
    assert missing(spec_of(Group(name="readers", purpose="read")), readers, by_aws) == []


def test_rights_on_a_bucket_that_nobody_named_are_a_loss() -> None:
    reports = {**bucket("reports"), "values": {**bucket("reports")["values"], "arn": "arn:aws:s3:::reports-offline"}}
    group_of = resource("aws_iam_group.analysts", name="analysts")
    spec = spec_of(Bucket(name="reports", purpose="reports"), Group(name="analysts", purpose="read"))

    def lost(*names: str, given: IntentSpec = spec) -> list[str]:
        rights = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": [f"arn:aws:s3:::{name}/*" for name in names]}
        inline = resource("aws_iam_group_policy.a", group="analysts", policy=policy(rights))
        return missing(given, reports, group_of, inline)

    assert lost("reports-offline") == []
    assert lost("reports") == ["names reports"]
    assert lost("reports-offline", "*") == ["names *"]
    assert lost("reports-offline", "archive", given=spec.model_copy(update={"named_buckets": ("archive",)})) == []


def test_a_role_that_uses_a_bucket_may_use_its_key_too() -> None:
    files = bucket("scans", arn="arn:aws:s3:::scans-offline")
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn("scans")}]}
    kind = "aws_s3_bucket_server_side_encryption_configuration.a"
    stack = [files, key("scans"), resource(kind, bucket="scans", rule=[encryption])]
    spec = spec_of(Bucket(name="scans", purpose="scans", own_key=True), Role(name="app", purpose="app"))

    def lost(*given: Item) -> list[str]:
        inline = resource("aws_iam_role_policy.a", role="app", policy=policy(*given))
        return missing(spec, *stack, resource("aws_iam_role.app", name="app"), inline)

    reads = {"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::scans-offline/*"}
    opens = {"Effect": "Allow", "Action": ["kms:Decrypt"], "Resource": key_arn("scans")}
    assert lost(reads) == ["opens aws_s3_bucket.scans"]
    assert lost(reads, {**opens, "Resource": key_arn("other")}) == ["opens aws_s3_bucket.scans"]
    assert lost(reads, opens) == []


GITHUB = "token.actions.githubusercontent.com"


@pytest.mark.parametrize(
    ("site", "condition", "lost"),
    [
        (GITHUB, {"StringLike": {f"{GITHUB}:sub": "repo:shop/web:*"}}, []),
        (GITHUB, {"StringLike": {f"{GITHUB}:sub": "*"}}, [f"lets in everyone who signs in at {GITHUB}"]),
        (GITHUB, {"StringEquals": {f"{GITHUB}:aud": "sts"}}, [f"lets in everyone who signs in at {GITHUB}"]),
        (GITHUB, None, [f"lets in everyone who signs in at {GITHUB}"]),
        ("cognito-identity.amazonaws.com", {"StringEquals": {"cognito-identity.amazonaws.com:aud": "pool"}}, []),
    ],
)
def test_a_role_for_another_sign_in_names_who_may_use_it(site: str, condition: Item | None, lost: list[str]) -> None:
    provider = site if site.endswith("amazonaws.com") else f"arn:aws:iam::000000000000:oidc-provider/{site}"
    trust = policy(allow({"Federated": provider}, "sts:AssumeRoleWithWebIdentity", Condition=condition))
    rights = policy({"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::a/*"})
    found = missing(
        spec_of(Role(name="app", purpose="app")),
        resource("aws_iam_role.app", name="app", assume_role_policy=trust),
        resource("aws_iam_role_policy.a", role="app", policy=rights),
    )
    assert found == lost


def test_a_key_from_outside_the_stack_is_named() -> None:
    def using(arn: str | None) -> tuple[str, ...]:
        rule = {"apply_server_side_encryption_by_default": [{"sse_algorithm": "aws:kms", "kms_master_key_id": arn}]}
        kind = "aws_s3_bucket_server_side_encryption_configuration.a"
        return keys_from_outside(plan(bucket(), key(), resource(kind, bucket="logs", rule=[rule])))

    assert using(key_arn()) == using(None) == ()
    assert using("arn:aws:kms:us-east-1:111122223333:key/shared") == ("aws_s3_bucket.logs",)


def storing(*, online: bool = True, tables: tuple[str, ...] = (), service: str = "s3", **given: Any) -> list[str]:
    actions = given.get("actions", ("s3:GetObject", "s3:PutObject"))
    file = {"Effect": "Allow", "Action": list(actions), "Resource": given.get("file", "arn:aws:s3:::files/*")}
    use = {"Effect": "Allow", "Action": ["kms:Decrypt", "kms:GenerateDataKey"], "Resource": key_arn("files")}
    encryption = {"apply_server_side_encryption_by_default": [{"kms_master_key_id": key_arn("files")}]}
    return missing(
        spec_of(
            Network(name="main", purpose="net"),
            Bucket(name="files", purpose="files", own_key=True),
            Server(name="web", purpose="shop", open_to_internet=online, stores_in=("files",)),
        ),
        resource("aws_vpc.main", main_route_table_id="rtb-main"),
        resource("aws_subnet.a", vpc_id="aws_vpc.main"),
        bucket("files", arn="arn:aws:s3:::files"),
        key("files"),
        resource("aws_s3_bucket_server_side_encryption_configuration.a", bucket="files", rule=[encryption]),
        resource("aws_iam_role.web", name="web"),
        resource("aws_iam_instance_profile.web", name="web", role="web"),
        resource("aws_iam_role_policy.a", role="web", policy=policy(file, *([use] if given.get("key", True) else []))),
        resource(
            "aws_instance.web",
            vpc_security_group_ids=["sg-web"],
            subnet_id="aws_subnet.a",
            associate_public_ip_address=False,
            iam_instance_profile="web",
        ),
        group("web"),
        resource(
            "aws_vpc_endpoint.s3",
            vpc_id="aws_vpc.main",
            service_name=f"com.amazonaws.us-east-1.{service}",
            route_table_ids=list(tables),
        ),
    )


def test_a_server_that_stores_files_needs_rights_the_key_and_a_way_to_s3() -> None:
    ways = {"online": False, "tables": ("rtb-main",)}
    assert storing(**ways) == []
    assert storing(**ways, actions=("s3:GetObject",)) == ["stores_files"]
    assert storing(**ways, file="arn:aws:s3:::other/*") == ["stores_files"]
    assert storing(**ways, key=False) == ["stores_files"]
    assert storing(online=False) == ["reaches_storage"]
    assert storing(online=False, tables=("rtb-main",), service="dynamodb") == ["reaches_storage"]


def test_a_spec_names_only_its_own_servers_and_buckets() -> None:
    def refuses(*parts: Required) -> bool:
        try:
            IntentSpec.model_validate({**intent().model_dump(), "resources": [part.model_dump() for part in parts]})
        except ValueError:
            return True
        return False

    web = Server(name="web", purpose="shop")
    assert not refuses(web, Database(name="orders", purpose="orders", reached_by=("web",)))
    assert refuses(web, Database(name="orders", purpose="orders", reached_by=("jobs",)))
    assert refuses(web, Folder(name="shared", purpose="files", reached_by=()))
    assert refuses(Server(name="web", purpose="shop", stores_in=("files",)))
