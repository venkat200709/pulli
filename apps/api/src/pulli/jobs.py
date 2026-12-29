from pulli import hcl
from pulli.intent import ExpiresAfter, IntentSpec, Job, KeepsVersions, OwnKey, Required
from pulli.plan import Plan, attached, first, managed, written
from pulli.shapes import Frozen


class Loss(Frozen):
    resource: str
    job: str
    does: str

    @property
    def message(self) -> str:
        return f"{self.resource} is missing" if self.job == "exists" else f"{self.resource} does not {self.does}"


def _versions(plan: Plan, address: str) -> bool:
    return any(
        first(item["values"].get("versioning_configuration")).get("status") == "Enabled"
        for item in attached(plan, "aws_s3_bucket_versioning", "bucket", address)
    )


def _covers_everything(rule: dict[str, object]) -> bool:
    given = first(rule.get("filter"))
    return not rule.get("prefix") and not any(value for value in given.values())


def _expires(plan: Plan, address: str, days: int) -> bool:
    return any(
        rule.get("status") == "Enabled"
        and first(rule.get("expiration")).get("days") == days
        and _covers_everything(rule)
        for item in attached(plan, "aws_s3_bucket_lifecycle_configuration", "bucket", address)
        for rule in item["values"].get("rule") or []
    )


def _own_key(plan: Plan, address: str) -> bool:
    keys = {item["address"] for item in managed(plan) if item["type"] == "aws_kms_key"}
    expressions = written(plan)
    for item in attached(plan, "aws_s3_bucket_server_side_encryption_configuration", "bucket", address):
        for rule in expressions.get(item["address"], {}).get("rule", []):
            for default in rule.get("apply_server_side_encryption_by_default", []):
                if keys & set(default.get("kms_master_key_id", {}).get("references", [])):
                    return True
    return False


def does(job: Job, plan: Plan, address: str) -> bool:
    match job:
        case KeepsVersions():
            return _versions(plan, address)
        case ExpiresAfter(days=days):
            return _expires(plan, address, days)
        case OwnKey():
            return _own_key(plan, address)


def missing(resource: Required) -> Loss:
    return Loss(resource=resource.address, job="exists", does="exist")


def losses(intent: IntentSpec, plan: Plan) -> tuple[Loss, ...]:
    present = {item["address"] for item in managed(plan)}
    found: list[Loss] = []
    for resource in intent.resources:
        if resource.address not in present:
            found.append(missing(resource))
            continue
        found += [
            Loss(resource=resource.address, job=job.kind, does=str(job))
            for job in intent.jobs(resource)
            if not does(job, plan, resource.address)
        ]
    return tuple(found)


def missing_from_source(intent: IntentSpec, code: str) -> tuple[Loss, ...]:
    present = {block.address for block in hcl.blocks(code)}
    return tuple(missing(item) for item in intent.resources if item.address not in present)
