from collections.abc import Callable, Iterable, Iterator
from itertools import permutations
from typing import Any, Literal

from pydantic import ConfigDict, Field

from pulli import reach, rights
from pulli.intent import (
    DATABASE_PORTS,
    ExpiresAfter,
    GrantsRights,
    KeepsVersions,
    ReachedFromNetwork,
    ReceivesAccessLogs,
    RecordsCalls,
)
from pulli.jobs import bucket_policies, does, expiry_days, key_policies, keys_of
from pulli.plan import Plan, Resource, attached, first, linked, managed, values_of
from pulli.shapes import Frozen

ENCRYPTION = "aws_s3_bucket_server_side_encryption_configuration.bucket"
ARCHIVES = {"GLACIER", "DEEP_ARCHIVE", "GLACIER_IR"}
OBJECTS = "AWS::S3::Object"
WEB_PORTS = {"https": (443,), "any": (443, 80)}
MOST_ORDERS = 5000
AWS_POLICIES: dict[str, tuple[str, ...]] = {
    "AdministratorAccess": ("*",),
    "PowerUserAccess": ("ec2:*", "s3:*", "cloudwatch:*", "kms:*"),
    "ReadOnlyAccess": ("ec2:Describe*", "s3:Get*", "s3:List*", "cloudwatch:Get*", "cloudwatch:Describe*"),
    "job-function/ViewOnlyAccess": ("ec2:Describe*", "cloudwatch:Get*", "cloudwatch:Describe*"),
    "SecurityAudit": ("ec2:Describe*", "cloudwatch:Describe*"),
    "AmazonEC2FullAccess": ("ec2:*", "cloudwatch:*"),
    "AmazonEC2ReadOnlyAccess": ("ec2:Describe*", "cloudwatch:GetMetric*", "cloudwatch:Describe*"),
    "CloudWatchFullAccess": ("cloudwatch:*",),
    "CloudWatchFullAccessV2": ("cloudwatch:*",),
    "CloudWatchReadOnlyAccess": ("cloudwatch:Get*", "cloudwatch:Describe*", "cloudwatch:List*"),
    "AmazonS3FullAccess": ("s3:*",),
    "AmazonS3ReadOnlyAccess": ("s3:Get*", "s3:List*"),
}


class Door(Frozen):
    port: int
    protocol: Literal["tcp", "udp"] = "tcp"
    range: str | None = None


class Need(Frozen):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    has: dict[str, str | int | bool] = Field(default_factory=dict)
    at_least: dict[str, int] = Field(default_factory=dict)
    starts_with: dict[str, str] = Field(default_factory=dict)

    keeps_versions: bool = False
    expires_after: int | None = None
    never_expires: bool = False
    archives_after: int | None = None
    locks_for_days: int | None = None
    read_by: str | None = None
    receives_access_logs: bool = False
    own_key: bool = False

    stays_inside: bool = False
    no_public_address: bool = False
    serves_web: Literal["https", "any"] | None = None
    open_to_everyone: Door | None = None
    uses_role: bool = False
    disk_gb: int | None = None

    engine: Literal["postgres", "mysql", "mariadb"] | None = None
    is_replica: bool = False
    reached_from_network: bool = False
    reached_by_servers: int | None = None
    only_servers: bool = False

    subnets: int | None = None
    public_subnets: int | None = None
    private_subnets: int | None = None
    zones: int | None = None
    isolated: bool = False
    routes_through_nat: bool = False
    keeps_flow_logs_for: int | None = None
    only_lets_in: Door | None = None

    trusts: str | None = None
    only_from: str | None = None
    may: tuple[str, ...] = ()
    may_not: tuple[str, ...] = ()
    target: str | None = None
    members: int | None = None

    records_calls: bool = False
    records_objects: bool = False
    sends_to_cloudwatch: bool = False
    logs_kept_for_years: int | None = None

    alias: str | None = None
    key_open_to: str | None = None
    full_deletion_window: bool = False


def _of_kind(plan: Plan, kind: str) -> list[Resource]:
    return [item for item in managed(plan) if item["type"] == kind]


def _same(value: Any, wanted: str | int | bool) -> bool:
    if isinstance(wanted, bool) or value is None:
        return value is wanted
    return str(value) == str(wanted)


def _has(plan: Plan, address: str, need: Need) -> bool:
    values = values_of(plan, address)
    return (
        all(_same(values.get(name), wanted) for name, wanted in need.has.items())
        and all(int(values.get(name) or 0) >= least for name, least in need.at_least.items())
        and all(str(values.get(name) or "").startswith(text) for name, text in need.starts_with.items())
    )


def _rules(plan: Plan, bucket: str) -> list[dict[str, Any]]:
    beside = attached(plan, "aws_s3_bucket_lifecycle_configuration.bucket", bucket)
    inside = values_of(plan, bucket).get("lifecycle_rule") or []
    return [rule for item in beside for rule in item["values"].get("rule") or [] if rule.get("status") == "Enabled"] + [
        rule for rule in inside if rule.get("enabled") is True
    ]


def _archives(plan: Plan, bucket: str, days: int) -> bool:
    return any(
        step.get("days") == days and step.get("storage_class") in ARCHIVES
        for rule in _rules(plan, bucket)
        for step in rule.get("transition") or []
    )


def _locks(plan: Plan, bucket: str, days: int) -> bool:
    beside = attached(plan, "aws_s3_bucket_object_lock_configuration.bucket", bucket)
    inside = first(values_of(plan, bucket).get("object_lock_configuration"))
    given = [first(first(item["values"].get("rule")).get("default_retention")) for item in beside]
    given.append(first(first(inside.get("rule")).get("default_retention")))
    return any((item.get("days") or 0) >= days or (item.get("years") or 0) * 365 >= days for item in given)


def _with_kms(plan: Plan, bucket: str) -> bool:
    found = [first(item["values"].get("rule")) for item in attached(plan, ENCRYPTION, bucket)]
    chosen = [first(rule.get("apply_server_side_encryption_by_default")).get("sse_algorithm") for rule in found]
    return any(str(name).startswith("aws:kms") for name in chosen)


def _read_by(plan: Plan, bucket: str, account: str) -> bool:
    opened = rights.lets(bucket_policies(plan, bucket), account, "s3:GetObject")
    return opened and (not _with_kms(plan, bucket) or rights.lets(key_policies(plan, bucket), account, "kms:Decrypt"))


def _receives_logs(plan: Plan, bucket: str) -> bool:
    lists = [item["values"].get("acl") for item in attached(plan, "aws_s3_bucket_acl.bucket", bucket)]
    by_list = "log-delivery-write" in [*lists, values_of(plan, bucket).get("acl")] and not _with_kms(plan, bucket)
    return by_list or does(ReceivesAccessLogs(), plan, bucket)


def _online_subnet(plan: Plan, subnet: str) -> bool:
    chosen = attached(plan, "aws_route_table_association.subnet_id", subnet)
    tables = [name for item in chosen for name in linked(plan, item["address"], "route_table_id")]
    if not chosen:
        mains = {str(values_of(plan, name).get("main_route_table_id")) for name in linked(plan, subnet, "vpc_id")}
        tables = [
            item["address"]
            for kind in ("aws_default_route_table", "aws_main_route_table_association")
            for item in _of_kind(plan, kind)
            if mains & {str(item["values"].get("default_route_table_id"))} or kind.startswith("aws_main")
        ]
        tables += [name for item in tables for name in linked(plan, item, "route_table_id")]
    return any(_ways(plan, table, "gateway_id", "aws_internet_gateway") for table in tables)


def _ways(plan: Plan, table: str, path: str, kind: str) -> bool:
    routes = list(linked(plan, table, f"route.{path}"))
    for place in ("route_table_id", "default_route_table_id"):
        routes += [
            name for item in attached(plan, f"aws_route.{place}", table) for name in linked(plan, item["address"], path)
        ]
    return any(name.split(".")[0] == kind for name in routes)


def _public_address(plan: Plan, server: str) -> bool:
    given = values_of(plan, server).get("associate_public_ip_address")
    cards = values_of(plan, server).get("network_interface") or []
    subnets = linked(plan, server, "subnet_id")
    beside = attached(plan, "aws_eip.instance", server) + attached(plan, "aws_eip_association.instance_id", server)
    by_default = not subnets or any(values_of(plan, name).get("map_public_ip_on_launch") is True for name in subnets)
    return given is True or bool(beside) or (given is None and not cards and by_default)


def _online(plan: Plan, server: str) -> bool:
    subnets = linked(plan, server, "subnet_id")
    return _public_address(plan, server) and (not subnets or any(_online_subnet(plan, name) for name in subnets))


def _opened(door: reach.Opening, port: int, protocol: str) -> bool:
    numbers = {"tcp": "6", "udp": "17"}
    any_port = door.protocol in {"-1", "all"}
    return any_port or (door.protocol in {protocol, numbers[protocol]} and door.first <= port <= door.last)


def _open_to_everyone(plan: Plan, server: str, port: int, protocol: str) -> bool:
    return _online(plan, server) and any(
        door.public and _opened(door, port, protocol) for door in reach.doors_of(plan, server)
    )


def _stays_inside(plan: Plan, server: str) -> bool:
    return not (_online(plan, server) and any(door.public for door in reach.doors_of(plan, server)))


def _disk(plan: Plan, server: str, size: int) -> bool:
    values = values_of(plan, server)
    found = [item.get("volume_size") for item in values.get("root_block_device") or []]
    found += [item.get("volume_size") for item in values.get("ebs_block_device") or []]
    for item in attached(plan, "aws_volume_attachment.instance_id", server):
        found += [values_of(plan, name).get("size") for name in linked(plan, item["address"], "volume_id")]
    return size in found


def _servers_let_in(plan: Plan, address: str, engine: str | None, only: bool) -> int:
    port = int(values_of(plan, address).get("port") or DATABASE_PORTS.get(engine or "", 0))
    doors = [door for door in reach.doors_of(plan, address) if door.covers(port)]
    if any(door.public for door in doors) or (only and any(door.internal for door in doors)):
        return 0
    groups = {group for door in doors for group in door.groups}
    inside = any(door.internal for door in doors)
    servers = [item["address"] for item in _of_kind(plan, "aws_instance")]
    return sum(bool(groups & set(reach.groups_of(plan, name))) or inside for name in servers)


def _subnets(plan: Plan, network: str) -> list[Resource]:
    return attached(plan, "aws_subnet.vpc_id", network)


def _network(plan: Plan, network: str, need: Need) -> bool:
    subnets = _subnets(plan, network)
    online = [item for item in subnets if _online_subnet(plan, item["address"])]
    zones = {
        str(item["values"].get("availability_zone") or item["values"].get("availability_zone_id")) for item in subnets
    }
    ways_out = ("aws_internet_gateway", "aws_nat_gateway", "aws_egress_only_internet_gateway")
    return (
        len(subnets) >= (need.subnets or 0)
        and len(online) >= (need.public_subnets or 0)
        and len(subnets) - len(online) >= (need.private_subnets or 0)
        and len(zones - {"None"}) >= (need.zones or 0)
        and not (need.isolated and any(_of_kind(plan, kind) for kind in ways_out))
        and not (need.routes_through_nat and not _behind_nat(plan, subnets))
    )


def _behind_nat(plan: Plan, subnets: list[Resource]) -> bool:
    return any(
        _ways(plan, table, "nat_gateway_id", "aws_nat_gateway")
        for subnet in subnets
        for item in attached(plan, "aws_route_table_association.subnet_id", subnet["address"])
        for table in linked(plan, item["address"], "route_table_id")
    )


def _kept(plan: Plan, bucket: str, days: int) -> bool:
    found = expiry_days(plan, bucket)
    return not found or min(found) >= days


def _flow_logs(plan: Plan, network: str, days: int) -> bool:
    for item in attached(plan, "aws_flow_log.vpc_id", network):
        groups = [
            name
            for path in ("log_destination", "log_group_name")
            for name in linked(plan, item["address"], path)
            if name.startswith("aws_cloudwatch_log_group.")
        ]
        kept = [values_of(plan, name).get("retention_in_days") or days for name in groups]
        buckets = [name for name in linked(plan, item["address"], "log_destination") if name.startswith("aws_s3_buc")]
        if any(found >= days for found in kept) or any(_kept(plan, name, days) for name in buckets):
            return True
    return False


def _only_lets_in(plan: Plan, group: str, door: Door) -> bool:
    found = reach.openings_of(plan, group)
    return bool(found) and all(
        item.ranges == (door.range,)
        and not item.groups
        and (item.first, item.last) == (door.port, door.port)
        and _opened(item, door.port, door.protocol)
        for item in found
    )


def _trusting(plan: Plan, role: str, who: str) -> list[rights.Statement]:
    providers = _of_kind(plan, "aws_iam_openid_connect_provider")
    names = {who} | {str(item["values"].get("arn")) for item in providers if who in str(item["values"].get("url"))}
    return [
        item
        for item in rights.statements(values_of(plan, role).get("assume_role_policy"))
        if item.get("Effect") == "Allow" and any(name in str(item.get("Principal")) for name in names)
    ]


def _narrowed(statement: rights.Statement, start: str) -> bool:
    tests = statement.get("Condition")
    values = [str(value) for test in (tests or {}).values() for value in rights.texts_in(test)]
    return any(value.startswith(start) for value in values)


def _statements(plan: Plan, address: str) -> Iterator[rights.Statement]:
    yield from rights.granted_to(plan, address)
    for name in rights.managed_by_aws(plan, address):
        if name in AWS_POLICIES:
            yield {"Effect": "Allow", "Action": list(AWS_POLICIES[name]), "Resource": "*"}


def _targets(plan: Plan, target: str | None) -> list[str | None]:
    if target is None or target.startswith("arn:"):
        return [target]
    arns = [str(item["values"].get("arn")) for item in _of_kind(plan, target)]
    return [f"{arn}/any-file" if target == "aws_s3_bucket" else arn for arn in arns]


def _allowed(plan: Plan, address: str, action: str, target: str | None) -> bool:
    about = [
        item
        for item in _statements(plan, address)
        if (rights.touches(item, action, target) if target else rights.names_action(item, action))
    ]
    denied = any(item.get("Effect") == "Deny" and not item.get("Condition") for item in about)
    return any(item.get("Effect") == "Allow" for item in about) and not denied


def _rights(plan: Plan, address: str, need: Need) -> bool:
    targets = _targets(plan, need.target)
    return any(
        all(_allowed(plan, address, action, target) for action in need.may)
        and not any(_allowed(plan, address, action, target) for action in need.may_not)
        for target in targets
    )


def _members(plan: Plan, group: str) -> int:
    found: set[str] = set()
    for item in attached(plan, "aws_iam_group_membership.group", group):
        found |= set(map(str, item["values"].get("users") or []))
    for item in attached(plan, "aws_iam_user_group_membership.groups", group):
        found.add(str(item["values"].get("user")))
    return len(found)


def _objects(plan: Plan, trail: str) -> bool:
    values = values_of(plan, trail)
    simple = any(
        selector.get("read_write_type") in {None, "All"}
        and any(item.get("type") == OBJECTS for item in selector.get("data_resource") or [])
        for selector in values.get("event_selector") or []
    )
    advanced = any(
        any(OBJECTS in (field.get("equals") or []) for field in selector.get("field_selector") or [])
        and not any(field.get("field") == "readOnly" for field in selector.get("field_selector") or [])
        for selector in values.get("advanced_event_selector") or []
    )
    return simple or advanced


def _to_cloudwatch(plan: Plan, trail: str) -> bool:
    values = values_of(plan, trail)
    return bool(values.get("cloud_watch_logs_group_arn") and values.get("cloud_watch_logs_role_arn"))


def _trail_kept(plan: Plan, trail: str, years: int) -> bool:
    buckets = [name for name in linked(plan, trail, "s3_bucket_name") if name.startswith("aws_s3_bucket.")]
    return bool(buckets) and all(_kept(plan, name, years * 365) for name in buckets)


def _alias(plan: Plan, key: str, name: str) -> bool:
    return any(item["values"].get("name") == name for item in attached(plan, "aws_kms_alias.target_key_id", key))


def _key_open_to(plan: Plan, key: str, account: str) -> bool:
    item = next(found for found in managed(plan) if found["address"] == key)
    return rights.lets(rights.written_for(plan, item, "aws_kms_key_policy.key_id"), account, "kms:Decrypt")


Demand = tuple[str, bool, Callable[[], bool]]


def demands(plan: Plan, address: str, need: Need) -> list[Demand]:
    network = (
        need.subnets or need.public_subnets or need.private_subnets or need.zones or need.isolated
    ) or need.routes_through_nat
    return [
        ("settings", bool(need.has or need.at_least or need.starts_with), lambda: _has(plan, address, need)),
        ("keeps_versions", need.keeps_versions, lambda: does(KeepsVersions(), plan, address)),
        (
            "expires_after",
            need.expires_after is not None,
            lambda: does(ExpiresAfter(days=need.expires_after or 1), plan, address),
        ),
        ("never_expires", need.never_expires, lambda: not expiry_days(plan, address)),
        ("archives_after", need.archives_after is not None, lambda: _archives(plan, address, need.archives_after or 0)),
        ("locks_for_days", need.locks_for_days is not None, lambda: _locks(plan, address, need.locks_for_days or 0)),
        ("read_by", need.read_by is not None, lambda: _read_by(plan, address, need.read_by or "")),
        ("receives_access_logs", need.receives_access_logs, lambda: _receives_logs(plan, address)),
        ("own_key", need.own_key, lambda: bool(keys_of(plan, address))),
        ("stays_inside", need.stays_inside, lambda: _stays_inside(plan, address)),
        ("no_public_address", need.no_public_address, lambda: not _public_address(plan, address)),
        (
            "serves_web",
            need.serves_web is not None,
            lambda: any(_open_to_everyone(plan, address, port, "tcp") for port in WEB_PORTS[need.serves_web or "any"]),
        ),
        (
            "open_to_everyone",
            need.open_to_everyone is not None,
            lambda: (
                need.open_to_everyone is not None
                and _open_to_everyone(plan, address, need.open_to_everyone.port, need.open_to_everyone.protocol)
            ),
        ),
        ("uses_role", need.uses_role, lambda: bool(rights.roles_of(plan, address))),
        ("disk_gb", need.disk_gb is not None, lambda: _disk(plan, address, need.disk_gb or 0)),
        ("engine", need.engine is not None, lambda: values_of(plan, address).get("engine") == need.engine),
        ("is_replica", need.is_replica, lambda: bool(values_of(plan, address).get("replicate_source_db"))),
        (
            "reached_from_network",
            need.reached_from_network,
            lambda: does(ReachedFromNetwork(port=DATABASE_PORTS[need.engine or "postgres"]), plan, address),
        ),
        (
            "reached_by_servers",
            need.reached_by_servers is not None,
            lambda: _servers_let_in(plan, address, need.engine, need.only_servers) >= (need.reached_by_servers or 1),
        ),
        ("network", bool(network), lambda: _network(plan, address, need)),
        (
            "keeps_flow_logs_for",
            need.keeps_flow_logs_for is not None,
            lambda: _flow_logs(plan, address, need.keeps_flow_logs_for or 1),
        ),
        (
            "only_lets_in",
            need.only_lets_in is not None,
            lambda: need.only_lets_in is not None and _only_lets_in(plan, address, need.only_lets_in),
        ),
        (
            "trusts",
            need.trusts is not None,
            lambda: any(
                need.only_from is None or _narrowed(item, need.only_from)
                for item in _trusting(plan, address, need.trusts or "")
            ),
        ),
        (
            "rights",
            bool(need.may or need.may_not),
            lambda: does(GrantsRights(), plan, address) and _rights(plan, address, need),
        ),
        ("members", need.members is not None, lambda: _members(plan, address) >= (need.members or 0)),
        ("records_calls", need.records_calls, lambda: does(RecordsCalls(), plan, address)),
        ("records_objects", need.records_objects, lambda: _objects(plan, address)),
        ("sends_to_cloudwatch", need.sends_to_cloudwatch, lambda: _to_cloudwatch(plan, address)),
        (
            "logs_kept_for_years",
            need.logs_kept_for_years is not None,
            lambda: _trail_kept(plan, address, need.logs_kept_for_years or 1),
        ),
        ("alias", need.alias is not None, lambda: _alias(plan, address, need.alias or "")),
        ("key_open_to", need.key_open_to is not None, lambda: _key_open_to(plan, address, need.key_open_to or "")),
        (
            "full_deletion_window",
            need.full_deletion_window,
            lambda: values_of(plan, address).get("deletion_window_in_days") in {None, 30},
        ),
    ]


def unmet(plan: Plan, address: str, need: Need) -> tuple[str, ...]:
    return tuple(name for name, asked, holds in demands(plan, address, need) if asked and not holds())


class UnmetNeed(Frozen):
    need: int
    kind: str
    unmet: tuple[str, ...]


def missing(plan: Plan, needs: Iterable[Need]) -> tuple[UnmetNeed, ...]:
    wanted = list(needs)
    found: list[UnmetNeed] = []
    for kind in dict.fromkeys(need.kind for need in wanted):
        group = [(number, need) for number, need in enumerate(wanted) if need.kind == kind]
        addresses = [item["address"] for item in _of_kind(plan, kind)]
        gaps = {(number, name): unmet(plan, name, need) for number, need in group for name in addresses}
        found += _best(group, addresses, gaps)
    return tuple(sorted(found, key=lambda item: item.need))


def _best(
    group: list[tuple[int, Need]], addresses: list[str], gaps: dict[tuple[int, str], tuple[str, ...]]
) -> list[UnmetNeed]:
    seats: list[str | None] = [*addresses, *([None] * max(0, len(group) - len(addresses)))]
    best: list[UnmetNeed] | None = None
    for turn, order in enumerate(permutations(seats, len(group))):
        given = [
            UnmetNeed(need=number, kind=need.kind, unmet=gaps[number, name] if name else ("exists",))
            for (number, need), name in zip(group, order, strict=True)
            if name is None or gaps[number, name]
        ]
        if best is None or sum(len(item.unmet) for item in given) < sum(len(item.unmet) for item in best):
            best = given
        if not best or turn >= MOST_ORDERS:
            break
    return best or []
