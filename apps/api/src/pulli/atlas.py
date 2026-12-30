import re
from collections import deque
from collections.abc import Iterable, Iterator
from typing import Literal

from pulli import reach, rights
from pulli.dots import DotResult
from pulli.jobs import keys_of
from pulli.plan import Plan, Resource, kind_of, linked, managed
from pulli.shapes import Frozen

INTERNET = "internet"
STORES = {"aws_s3_bucket", "aws_db_instance", "aws_efs_file_system"}
ALWAYS = {*STORES, "aws_instance", "aws_vpc", "aws_kms_key", "aws_cloudtrail", "aws_iam_group", "aws_iam_role"}
SUPPORTING = re.compile(
    r"aws_\w+_(?:policy|policy_attachment|attachment|association|configuration|access_block|versioning|rule|logging"
    r"|controls|acl|alias|subnet_group|parameter_group|option_group|mount_target|access_point|profile|membership"
    r"|certificates|notification)$"
    r"|aws_(?:default_\w+|security_group|subnet|route|route_table|internet_gateway|nat_gateway|egress_only\w+"
    r"|network_acl|network_interface|flow_log|vpc_\w+|eip|key_pair|cloudwatch_log_group|ebs_\w+|volume_\w+)$"
    r"|random_\w+$"
)
OPENS_NOTHING = re.compile(
    r"aws_(?:iam|cloudwatch|sns|sqs|config|guardduty|securityhub|budgets|ssm|secretsmanager|acm|route53|backup)_"
)
TRUSTED_BY = {"aws_iam_instance_profile", "aws_flow_log", "aws_cloudtrail", "aws_lambda_function"}
ANYONE = "s3-no-public-principal"
Kind = Literal["reach", "rights", "key", "records"]


class Place(Frozen):
    address: str
    kind: str
    network: str | None = None
    stores: bool = False
    holds: int = 0
    open: int = 0
    parts: tuple[str, ...] = ()


class Way(Frozen):
    source: str
    target: str
    kind: Kind
    says: str


class Atlas(Frozen):
    places: tuple[Place, ...]
    ways: tuple[Way, ...]
    exposed: tuple[tuple[str, ...], ...]
    ajar: tuple[Way, ...]
    unread: tuple[str, ...]


def _kind(address: str) -> str:
    return kind_of(address)


def _neighbours(plan: Plan) -> dict[str, set[str]]:
    known = {item["address"] for item in managed(plan)}
    beside: dict[str, set[str]] = {address: set() for address in known}
    for address in known:
        for targets in plan["links"].get(address, {}).values():
            for target in targets:
                if target in known and target != address:
                    beside[address].add(target)
                    beside[target].add(address)
    return beside


def _is_place(item: Resource, beside: dict[str, set[str]]) -> bool:
    if item["type"] == "aws_iam_role":
        return not any(_kind(other) in TRUSTED_BY for other in beside[item["address"]])
    return item["type"] in ALWAYS or not SUPPORTING.match(item["type"])


def _owners(places: list[str], beside: dict[str, set[str]]) -> dict[str, str]:
    first = sorted(places, key=lambda address: (_kind(address) == "aws_vpc", _kind(address) == "aws_kms_key"))
    owners, waiting = {address: address for address in first}, deque(first)
    while waiting:
        address = waiting.popleft()
        for other in sorted(beside[address]):
            if other not in owners:
                owners[other] = owners[address]
                waiting.append(other)
    return owners


def _network(plan: Plan, address: str) -> str | None:
    homes = [name for path in ("subnet_id", "db_subnet_group_name") for name in linked(plan, address, path)]
    homes += [item for target in _mounts(plan, address) for item in linked(plan, target, "subnet_id")]
    subnets = [name for home in homes for name in (linked(plan, home, "subnet_ids") or [home])]
    return next((name for subnet in subnets for name in linked(plan, subnet, "vpc_id")), None)


def _mounts(plan: Plan, address: str) -> list[str]:
    found = [item["address"] for item in managed(plan) if item["type"] == "aws_efs_mount_target"]
    return [name for name in found if address in linked(plan, name, "file_system_id")]


def _ports(ports: Iterable[str]) -> str:
    listed = list(dict.fromkeys(ports))
    return "every port" if "any" in listed else f"port {' and '.join(listed)}"


def _from_internet(plan: Plan, item: Resource, open_dots: set[str]) -> Iterator[Way]:
    address = item["address"]
    if item["type"] == "aws_s3_bucket" and f"{ANYONE}@{address}" in open_dots:
        yield Way(source=INTERNET, target=address, kind="rights", says="anyone, by its policy")
    if item["type"] in {"aws_instance", "aws_db_instance"} and (doors := reach.public_doors(plan, address)):
        yield Way(source=INTERNET, target=address, kind="reach", says=_ports(door.ports for door in doors))


def _ajar(plan: Plan, places: list[Resource]) -> Iterator[Way]:
    for item in places:
        if item["type"] in {"aws_instance", "aws_db_instance"}:
            address = item["address"]
            if doors := reach.doors_nobody_reaches(plan, address):
                yield Way(source=INTERNET, target=address, kind="reach", says=_ports(door.ports for door in doors))


def _from_server(plan: Plan, server: str, item: Resource) -> Iterator[Way]:
    address = item["address"]
    if item["type"] in {"aws_db_instance", "aws_efs_file_system", "aws_instance"} and address != server:
        doors = reach.doors_from(plan, server, address)
        if doors:
            yield Way(source=server, target=address, kind="reach", says=_ports(door.ports for door in doors))


def _by_rights(plan: Plan, who: str, holders: list[str], bucket: Resource) -> Iterator[Way]:
    can = [
        word
        for word, action in (("reads", "s3:GetObject"), ("writes", "s3:PutObject"))
        if any(rights.might(plan, holder, action, bucket["address"]) for holder in holders)
    ]
    if can:
        yield Way(source=who, target=bucket["address"], kind="rights", says=" and ".join(can))


def _ways(plan: Plan, places: list[Resource], open_dots: set[str]) -> Iterator[Way]:
    buckets = [item for item in places if item["type"] == "aws_s3_bucket"]
    shown = {item["address"] for item in places}
    for item in places:
        address = item["address"]
        yield from _from_internet(plan, item, open_dots)
        for key in sorted(keys_of(plan, address)):
            key = next(iter(linked(plan, key, "target_key_id")), key)
            if key in shown:
                yield Way(source=address, target=key, kind="key", says="encrypted with")
        if item["type"] == "aws_cloudtrail":
            for bucket in linked(plan, address, "s3_bucket_name"):
                yield Way(source=address, target=bucket, kind="records", says="records to")
        holders = rights.roles_of(plan, address) if item["type"] == "aws_instance" else [address]
        if item["type"] in {"aws_instance", "aws_iam_role", "aws_iam_group"}:
            for bucket in buckets:
                yield from _by_rights(plan, address, holders, bucket)
        if item["type"] == "aws_instance":
            for other in places:
                yield from _from_server(plan, address, other)


def _exposed(ways: Iterable[Way], stores: set[str]) -> tuple[tuple[str, ...], ...]:
    onward: dict[str, list[str]] = {}
    for way in ways:
        if way.kind in {"reach", "rights"}:
            onward.setdefault(way.source, []).append(way.target)
    routes: dict[str, tuple[str, ...]] = {INTERNET: (INTERNET,)}
    waiting = deque([INTERNET])
    while waiting:
        here = waiting.popleft()
        for target in onward.get(here, ()):
            if target not in routes:
                routes[target] = (*routes[here], target)
                waiting.append(target)
    return tuple(route for target, route in routes.items() if target in stores)


def atlas(plan: Plan, dots: Iterable[DotResult]) -> Atlas:
    beside = _neighbours(plan)
    places = [item for item in managed(plan) if _is_place(item, beside)]
    owners = _owners([item["address"] for item in places], beside)
    states: dict[str, list[str]] = {}
    open_dots: set[str] = set()
    for dot in dots:
        address = dot.dot.split("@", 1)[1]
        states.setdefault(owners.get(address, address), []).append(dot.state)
        if dot.state == "open":
            open_dots.add(dot.dot)
    parts: dict[str, list[str]] = {}
    for address, owner in owners.items():
        if address != owner:
            parts.setdefault(owner, []).append(address)
    ways = tuple(dict.fromkeys(_ways(plan, places, open_dots)))
    return Atlas(
        places=tuple(
            Place(
                address=item["address"],
                kind=item["type"],
                network=_network(plan, item["address"]),
                stores=item["type"] in STORES,
                holds=states.get(item["address"], []).count("holds"),
                open=states.get(item["address"], []).count("open"),
                parts=tuple(sorted(parts.get(item["address"], []))),
            )
            for item in places
        ),
        ways=ways,
        exposed=_exposed(ways, {item["address"] for item in places if item["type"] in STORES}),
        ajar=tuple(_ajar(plan, places)),
        unread=tuple(
            item["address"]
            for item in places
            if item["type"] not in ALWAYS and not OPENS_NOTHING.match(item["type"] + "_")
        ),
    )
