from collections.abc import Sequence
from typing import Any

from pulli import hcl, reach, rights
from pulli.intent import (
    Bucket,
    ExpiresAfter,
    ExpiresEverything,
    GrantsRights,
    Group,
    IntentSpec,
    Job,
    KeepsVersions,
    OwnKey,
    ReachedByServers,
    ReachedFromNetwork,
    ReceivesAccessLogs,
    RecordsCalls,
    Role,
    RunsEngine,
    ServesWeb,
    SharedWith,
    StaysInside,
    StaysPrivate,
)
from pulli.plan import Plan, attached, first, linked, managed, values_of
from pulli.shapes import Frozen

DEFAULT_KEY = "apply_server_side_encryption_by_default.kms_master_key_id"
ENCRYPTION = "aws_s3_bucket_server_side_encryption_configuration.bucket"
KEY_PATHS = {"aws_db_instance": "kms_key_id", "aws_efs_file_system": "kms_key_id", "aws_cloudtrail": "kms_key_id"}
CLOUDTRAIL, ACCESS_LOGS = "cloudtrail.amazonaws.com", "logging.s3.amazonaws.com"


class Loss(Frozen):
    resource: str
    job: str
    does: str

    @property
    def message(self) -> str:
        return f"{self.resource} is missing" if self.job == "exists" else f"{self.resource} does not {self.does}"


def _versions(plan: Plan, address: str) -> bool:
    return first(values_of(plan, address).get("versioning")).get("enabled") is True or any(
        first(item["values"].get("versioning_configuration")).get("status") == "Enabled"
        for item in attached(plan, "aws_s3_bucket_versioning.bucket", address)
    )


def _covers_everything(rule: dict[str, object]) -> bool:
    given = first(rule.get("filter"))
    return not rule.get("prefix") and not rule.get("tags") and not any(value for value in given.values())


def _deletion_rules(plan: Plan, address: str) -> list[dict[str, object]]:
    beside = [
        rule
        for item in attached(plan, "aws_s3_bucket_lifecycle_configuration.bucket", address)
        for rule in item["values"].get("rule") or []
        if rule.get("status") == "Enabled"
    ]
    inside = [rule for rule in values_of(plan, address).get("lifecycle_rule") or [] if rule.get("enabled") is True]
    return [rule for rule in beside + inside if _covers_everything(rule)]


def _expires(plan: Plan, address: str, days: int) -> bool:
    return any(first(rule.get("expiration")).get("days") == days for rule in _deletion_rules(plan, address))


def _forgets(plan: Plan, address: str, days: int) -> bool:
    old = [first(rule.get("noncurrent_version_expiration")) for rule in _deletion_rules(plan, address)]
    return any(
        days in (item.get("noncurrent_days"), item.get("days")) and not item.get("newer_noncurrent_versions")
        for item in old
    )


def keys_of(plan: Plan, address: str) -> set[str]:
    keys = {item["address"] for item in managed(plan) if item["type"] in {"aws_kms_key", "aws_kms_alias"}}
    if path := KEY_PATHS.get(address.split(".")[0]):
        used = linked(plan, address, path)
    else:
        beside = attached(plan, ENCRYPTION, address)
        used = [name for item in beside for name in linked(plan, item["address"], f"rule.{DEFAULT_KEY}")]
        used += linked(plan, address, f"server_side_encryption_configuration.rule.{DEFAULT_KEY}")
    return keys & set(used)


def _key_values(plan: Plan, address: str) -> list[Any]:
    if path := KEY_PATHS.get(address.split(".")[0]):
        return [values_of(plan, address).get(path)]
    beside = [item["values"] for item in attached(plan, ENCRYPTION, address)]
    inside = [first(values_of(plan, address).get("server_side_encryption_configuration"))]
    rules = [first(item.get("rule")) for item in beside + inside]
    return [first(rule.get("apply_server_side_encryption_by_default")).get("kms_master_key_id") for rule in rules]


def keys_from_outside(plan: Plan) -> tuple[str, ...]:
    kinds = {"aws_s3_bucket", *KEY_PATHS}
    found = [item["address"] for item in managed(plan) if item["type"] in kinds]
    return tuple(name for name in found if any(_key_values(plan, name)) and not keys_of(plan, name))


def _key_policies(plan: Plan, address: str) -> list[rights.Statement]:
    found = keys_of(plan, address)
    found |= {name for alias in found for name in linked(plan, alias, "target_key_id")}
    keys = [item for item in managed(plan) if item["address"] in found and item["type"] == "aws_kms_key"]
    return [text for item in keys for text in rights.written_for(plan, item, "aws_kms_key_policy.key_id")]


def _bucket_policies(plan: Plan, address: str) -> list[rights.Statement]:
    items = [item for item in managed(plan) if item["address"] == address]
    return [text for item in items for text in rights.written_for(plan, item, "aws_s3_bucket_policy.bucket")]


def _shared(plan: Plan, address: str, accounts: tuple[str, ...]) -> bool:
    bucket, key = _bucket_policies(plan, address), _key_policies(plan, address)
    return all(
        rights.lets(bucket, account, "s3:GetObject") and rights.lets(key, account, "kms:Decrypt")
        for account in accounts
    )


def _without_key(plan: Plan, address: str) -> bool:
    beside = attached(plan, ENCRYPTION, address)
    rules = [first(item["values"].get("rule")) for item in beside]
    rules += [first(first(values_of(plan, address).get("server_side_encryption_configuration")).get("rule"))]
    chosen = [first(rule.get("apply_server_side_encryption_by_default")).get("sse_algorithm") for rule in rules]
    return not any(str(name).startswith("aws:kms") for name in chosen if name)


def _records(plan: Plan, address: str) -> bool:
    buckets = [name for name in linked(plan, address, "s3_bucket_name") if name.startswith("aws_s3_bucket.")]
    writes = any(
        rights.lets(_bucket_policies(plan, name), CLOUDTRAIL, "s3:PutObject")
        and rights.lets(_bucket_policies(plan, name), CLOUDTRAIL, "s3:GetBucketAcl")
        for name in buckets
    )
    key = values_of(plan, address).get("kms_key_id")
    return writes and (not key or rights.lets(_key_policies(plan, address), CLOUDTRAIL, "kms:GenerateDataKey"))


def _private(plan: Plan, address: str, findings: Sequence[dict[str, Any]]) -> bool:
    results = {(item["check"], item["resource"]): item["result"] for item in findings if item["tool"] == "opa"}
    wanted = [("pulli.s3_no_public_principal", address)]
    wanted += [
        ("pulli.kms_no_public_principal", name) for name in keys_of(plan, address) if name.startswith("aws_kms_key.")
    ]
    return all(results.get(name) == "pass" for name in wanted)


def does(job: Job, plan: Plan, address: str, findings: Sequence[dict[str, Any]] = ()) -> bool:
    match job:
        case StaysPrivate():
            return _private(plan, address, findings)
        case KeepsVersions():
            return _versions(plan, address)
        case ExpiresAfter(days=days):
            return _expires(plan, address, days)
        case ExpiresEverything(days=days):
            return _expires(plan, address, days) and _forgets(plan, address, days)
        case OwnKey():
            return bool(keys_of(plan, address))
        case SharedWith(accounts=accounts):
            return _shared(plan, address, accounts)
        case ReceivesAccessLogs():
            written = rights.lets(_bucket_policies(plan, address), ACCESS_LOGS, "s3:PutObject")
            return written and _without_key(plan, address)
        case RunsEngine(engine=engine):
            return values_of(plan, address).get("engine") == engine
        case ServesWeb():
            return reach.serves_web(plan, address)
        case StaysInside():
            return reach.stays_inside(plan, address)
        case ReachedByServers(port=port, servers=servers):
            return reach.from_servers(plan, address, port, servers)
        case ReachedFromNetwork(port=port):
            return reach.from_network(plan, address, port)
        case RecordsCalls():
            return _records(plan, address)
        case GrantsRights():
            return rights.grants_something(plan, address)


def _lost_buckets(intent: IntentSpec, plan: Plan) -> list[Loss]:
    if not any(isinstance(item, Bucket) for item in intent.resources):
        return []
    return [
        Loss(resource=item.address, job=f"names {name}", does=f"leave out {name}, a bucket that nobody named")
        for item in intent.resources
        if isinstance(item, Role | Group)
        for name in rights.buckets_elsewhere(plan, item.address)
        if name not in intent.named_buckets
    ]


def _locked_out(intent: IntentSpec, plan: Plan) -> list[Loss]:
    return [
        Loss(resource=item.address, job=f"opens {bucket}", does=f"use the KMS key of {bucket}, which its files need")
        for item in intent.resources
        if isinstance(item, Role | Group)
        for bucket in rights.buckets_used(plan, item.address)
        for key in keys_of(plan, bucket)
        if key.startswith("aws_kms_key.") and not rights.opens(plan, item.address, key)
    ]


def buckets_from_outside(plan: Plan) -> tuple[str, ...]:
    found = [item["address"] for item in managed(plan) if item["type"] in {"aws_iam_role", "aws_iam_group"}]
    return tuple(dict.fromkeys(name for address in found for name in rights.buckets_elsewhere(plan, address)))


def missing(address: str) -> Loss:
    return Loss(resource=address, job="exists", does="exist")


def losses(intent: IntentSpec, plan: Plan, findings: Sequence[dict[str, Any]] = ()) -> tuple[Loss, ...]:
    present = {item["address"] for item in managed(plan)}
    found = [missing(item.address) for item in intent.resources if item.address not in present]
    for duty in (duty for item in intent.resources for duty in intent.duties(item)):
        if duty.address not in present:
            found.append(missing(duty.address))
        elif not does(duty.job, plan, duty.address, findings):
            found.append(Loss(resource=duty.address, job=duty.job.kind, does=str(duty.job)))
    named = [account for item in intent.resources if isinstance(item, Bucket) for account in item.read_by]
    for address, who in rights.strangers(plan, named):
        found.append(
            Loss(resource=address, job=f"lets in {who}", does=f"keep out {who}, whom the request does not name")
        )
    return tuple(dict.fromkeys(found + _lost_buckets(intent, plan) + _locked_out(intent, plan)))


def missing_from_source(intent: IntentSpec, code: str) -> tuple[Loss, ...]:
    present = {block.address for block in hcl.blocks(code)}
    return tuple(missing(item.address) for item in intent.resources if item.address not in present)
