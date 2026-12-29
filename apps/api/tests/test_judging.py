import pytest

from pulli.dots import advice, fixed, judge, newcomers
from pulli.intent import IntentSpec, Sensitivity
from pulli.jobs import losses
from pulli.library import Library
from tests.builders import SECURE, bucket, finding, intent, plan, resource, to

V7, V5 = "cis-aws-7.1.0", "cis-aws-5.0.0"
BLOCK_CHECKS = ("CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56")
BLOCK = "aws_s3_bucket_public_access_block"


def state(library: Library, built: dict, findings: list, slug: str, address: str = "aws_s3_bucket.logs") -> str:
    dots = [dot for dot in fixed(library, V7, intent("logs", "other")) if dot.id == f"{slug}@{address}"]
    return judge(library, dots, built, findings, SECURE)[0].state


def block_findings(address: str, result: str = "pass") -> list:
    return [finding(check, address, result) for check in BLOCK_CHECKS]


def test_the_benchmark_version_decides_the_dots(library: Library) -> None:
    assert [dot.number for dot in fixed(library, V7, intent())] == ["3.1.4", "3.1.1", "3.1.5", "2.21"]
    assert [dot.number for dot in fixed(library, V5, intent())] == ["2.1.4", "2.1.1"]
    assert len(fixed(library, V7, intent("logs", "invoices"))) == 8


def test_a_missing_result_never_holds(library: Library) -> None:
    findings = [finding("CKV2_AWS_6", "aws_s3_bucket.logs")]
    assert state(library, plan(bucket()), findings, "s3-block-public-access") == "open"


def test_a_block_counts_only_for_its_own_bucket(library: Library) -> None:
    built = plan(bucket("logs"), bucket("other"), resource(f"{BLOCK}.x", to("logs")))
    findings = [finding("CKV2_AWS_6", f"aws_s3_bucket.{name}") for name in ("logs", "other")]
    findings += block_findings(f"{BLOCK}.x")
    assert state(library, built, findings, "s3-block-public-access") == "holds"
    assert state(library, built, findings, "s3-block-public-access", "aws_s3_bucket.other") == "open"


def test_a_bucket_named_by_text_is_linked(library: Library) -> None:
    built = plan(bucket("logs"), resource(f"{BLOCK}.x", bucket="logs"))
    findings = [finding("CKV2_AWS_6", "aws_s3_bucket.logs"), *block_findings(f"{BLOCK}.x")]
    assert state(library, built, findings, "s3-block-public-access") == "holds"


@pytest.mark.parametrize("result", ["fail", "skip"])
def test_one_check_that_does_not_pass_opens_the_dot(library: Library, result: str) -> None:
    findings = [finding("CKV_AWS_145", "aws_s3_bucket.logs", result)]
    assert state(library, plan(bucket()), findings, "s3-encrypt-with-managed-key") == "open"


def test_evidence_points_at_the_line_that_satisfies_the_check(library: Library) -> None:
    built = plan(bucket("logs"), resource(f"{BLOCK}.logs", to("logs")))
    findings = [finding("CKV2_AWS_6", "aws_s3_bucket.logs"), *block_findings(f"{BLOCK}.logs")]
    dot = fixed(library, V7, intent())[:1]
    lines = {item.check: item.line for item in judge(library, dot, built, findings, SECURE)[0].evidence}
    assert lines == {"CKV2_AWS_6": 1, "CKV_AWS_53": 7, "CKV_AWS_54": 8, "CKV_AWS_55": 9, "CKV_AWS_56": 10}


def test_a_bucket_nobody_asked_for_brings_its_own_dots(library: Library) -> None:
    known = fixed(library, V7, intent())
    found = newcomers(library, V7, plan(bucket("logs"), bucket("access")), known)
    assert {dot.resource for dot in found} == {"aws_s3_bucket.access"}
    assert len(found) == 4


def test_a_check_without_a_control_is_advice(library: Library) -> None:
    findings = [
        finding("CKV_AWS_18", "aws_s3_bucket.logs", "fail"),
        finding("CKV_AWS_145", "aws_s3_bucket.logs", "fail"),
    ]
    assert [(item.check, item.line) for item in advice(library, findings, SECURE)] == [("CKV_AWS_18", 1)]


def missing(spec: IntentSpec, *items: dict) -> list[str]:
    return [loss.job for loss in losses(spec, plan(*items))]


def test_a_deleted_bucket_is_a_loss() -> None:
    assert missing(intent("logs", "invoices"), bucket("logs")) == ["exists"]


def test_versions_must_be_on_for_the_right_bucket() -> None:
    spec = intent(keeps_versions=True)
    kind = "aws_s3_bucket_versioning"
    on, off = [{"status": "Enabled"}], [{"status": "Suspended"}]
    assert missing(spec, bucket(), resource(f"{kind}.a", to(), versioning_configuration=on)) == []
    assert missing(spec, bucket(), resource(f"{kind}.a", to(), versioning_configuration=off)) == ["keeps_versions"]
    assert missing(spec, bucket(), resource(f"{kind}.a", to("other"), versioning_configuration=on)) == [
        "keeps_versions"
    ]


def test_jobs_written_inside_the_bucket_block_count() -> None:
    rule = {"enabled": True, "expiration": [{"days": 30}], "prefix": "", "tags": None}
    whole = bucket(
        versioning=[{"enabled": True}],
        lifecycle_rule=[{**rule, "noncurrent_version_expiration": [{"days": 30}]}],
    )
    encryption = {"kms_master_key_id": {"references": ["aws_kms_key.logs.arn", "aws_kms_key.logs"]}}
    whole["written"]["expressions"]["server_side_encryption_configuration"] = [
        {"rule": [{"apply_server_side_encryption_by_default": [encryption]}]}
    ]
    spec = intent(keeps_versions=True, expires_after_days=30, sensitivity=Sensitivity.CONFIDENTIAL)
    assert missing(spec, whole, resource("aws_kms_key.logs")) == []
    part = bucket(versioning=[{"enabled": False}], lifecycle_rule=[{**rule, "tags": {"kind": "tmp"}}])
    assert missing(spec, part) == ["keeps_versions", "expires_everything", "own_key"]


def test_deletion_must_cover_every_object_after_the_right_number_of_days() -> None:
    def with_rule(**changes: object) -> list[str]:
        rule = {"status": "Enabled", "expiration": [{"days": 30}], "filter": [{"prefix": ""}], **changes}
        attached = resource("aws_s3_bucket_lifecycle_configuration.a", to(), rule=[rule])
        return missing(intent(expires_after_days=30), bucket(), attached)

    assert with_rule() == []
    assert with_rule(status="Disabled") == ["expires_after"]
    assert with_rule(expiration=[{"days": 31}]) == ["expires_after"]
    assert with_rule(filter=[{"prefix": "tmp/"}]) == ["expires_after"]


def test_deletion_of_a_bucket_with_versions_must_reach_the_old_ones() -> None:
    def with_old(**old: object) -> list[str]:
        rule = {"status": "Enabled", "expiration": [{"days": 30}], "noncurrent_version_expiration": [old]}
        kinds = ("aws_s3_bucket_versioning.a", "aws_s3_bucket_lifecycle_configuration.a")
        versions = resource(kinds[0], to(), versioning_configuration=[{"status": "Enabled"}])
        spec = intent(keeps_versions=True, expires_after_days=30)
        return missing(spec, bucket(), versions, resource(kinds[1], to(), rule=[rule]))

    assert with_old(noncurrent_days=30, newer_noncurrent_versions=None) == []
    assert with_old() == ["expires_everything"]
    assert with_old(noncurrent_days=90) == ["expires_everything"]
    assert with_old(noncurrent_days=30, newer_noncurrent_versions=3) == ["expires_everything"]


def test_confidential_data_needs_its_own_key() -> None:
    spec = intent(sensitivity=Sensitivity.CONFIDENTIAL)
    kind = "aws_s3_bucket_server_side_encryption_configuration"
    encrypted = resource(f"{kind}.a", to())
    default = {"kms_master_key_id": {"references": ["aws_kms_key.logs.arn", "aws_kms_key.logs"]}}
    encrypted["written"]["expressions"]["rule"] = [{"apply_server_side_encryption_by_default": [default]}]
    assert missing(spec, bucket(), encrypted, resource("aws_kms_key.logs")) == []
    assert missing(spec, bucket(), encrypted) == ["own_key"]
    assert missing(spec, bucket()) == ["own_key"]
