from typing import Any

from pulli.dots import DotResult, Evidence
from pulli.intent import IntentSpec, Required, Sensitivity
from pulli.jobs import Loss
from pulli.repair_rule import Judged

SECURE = """resource "aws_s3_bucket" "logs" {
  bucket_prefix = "app-logs-"
}

resource "aws_s3_bucket_public_access_block" "logs" {
  bucket                  = aws_s3_bucket.logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
"""


def intent(*names: str, sensitivity: Sensitivity = Sensitivity.INTERNAL, **jobs: Any) -> IntentSpec:
    resources = tuple(Required(name=name, purpose=name, **jobs) for name in names or ("logs",))
    return IntentSpec(title="app-logs", resources=resources, sensitivity=sensitivity, region="us-east-1")


def resource(address: str, references: tuple[str, ...] = (), **values: Any) -> dict[str, Any]:
    kind, name = address.split(".")
    return {
        "planned": {"address": address, "mode": "managed", "type": kind, "name": name, "values": values},
        "written": {
            "address": address,
            "expressions": {"bucket": {"references": list(references)}} if references else {},
        },
    }


def plan(*items: dict[str, Any]) -> dict[str, Any]:
    return {
        "planned_values": {"root_module": {"resources": [item["planned"] for item in items]}},
        "configuration": {"root_module": {"resources": [item["written"] for item in items]}},
    }


def bucket(name: str = "logs", **values: Any) -> dict[str, Any]:
    return resource(f"aws_s3_bucket.{name}", bucket=name, **values)


def to(name: str = "logs") -> tuple[str, str]:
    return (f"aws_s3_bucket.{name}.id", f"aws_s3_bucket.{name}")


def finding(check: str, address: str, result: str = "pass", tool: str = "checkov") -> dict[str, Any]:
    return {"tool": tool, "check": check, "name": check, "resource": address, "result": result}


def dot(name: str, state: str) -> DotResult:
    result = "pass" if state == "holds" else "fail"
    return DotResult.model_validate(
        {"dot": name, "state": state, "evidence": [Evidence(tool="opa", check="x", resource="r", result=result)]}
    )


def judged(
    held: set[str] | None = None,
    failed: set[str] | None = None,
    resources: set[str] | None = None,
    losses: tuple[Loss, ...] = (),
    dots: tuple[DotResult, ...] = (),
) -> Judged:
    return Judged(
        dots=dots,
        held=tuple(sorted(held or ())),
        failed=tuple(sorted(failed or ())),
        resources=tuple(sorted(resources or ())),
        losses=losses,
    )
