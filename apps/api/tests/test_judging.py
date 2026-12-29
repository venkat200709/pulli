import pytest

from pulli.dots import advice, fixed, judge, newcomers
from pulli.intent import Sensitivity
from pulli.library import Library
from tests.builders import SECURE, bucket, finding, intent, plan, resource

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
    findings = [finding("pulli.s3_public_access_block", "aws_s3_bucket.logs", tool="opa")]
    assert state(library, plan(bucket()), findings, "s3-block-public-access") == "open"


def test_a_block_counts_only_for_its_own_bucket(library: Library) -> None:
    built = plan(bucket("logs"), bucket("other"), resource(f"{BLOCK}.x", bucket="logs"))
    findings = [
        finding("pulli.s3_public_access_block", f"aws_s3_bucket.{name}", tool="opa") for name in ("logs", "other")
    ]
    findings += block_findings(f"{BLOCK}.x")
    assert state(library, built, findings, "s3-block-public-access") == "holds"
    assert state(library, built, findings, "s3-block-public-access", "aws_s3_bucket.other") == "open"


def test_a_bucket_named_by_text_is_linked(library: Library) -> None:
    built = plan(bucket("logs"), resource(f"{BLOCK}.x", bucket="logs"))
    findings = [
        finding("pulli.s3_public_access_block", "aws_s3_bucket.logs", tool="opa"),
        *block_findings(f"{BLOCK}.x"),
    ]
    assert state(library, built, findings, "s3-block-public-access") == "holds"


@pytest.mark.parametrize("result", ["fail", "skip"])
def test_one_check_that_does_not_pass_opens_the_dot(library: Library, result: str) -> None:
    findings = [finding("pulli.s3_encryption", "aws_s3_bucket.logs", result, "opa")]
    assert state(library, plan(bucket()), findings, "s3-encrypt-with-managed-key") == "open"


def test_evidence_points_at_the_line_that_satisfies_the_check(library: Library) -> None:
    built = plan(bucket("logs"), resource(f"{BLOCK}.logs", bucket="logs"))
    findings = [
        finding("pulli.s3_public_access_block", "aws_s3_bucket.logs", tool="opa"),
        *block_findings(f"{BLOCK}.logs"),
    ]
    dot = fixed(library, V7, intent())[:1]
    lines = {item.check: item.line for item in judge(library, dot, built, findings, SECURE)[0].evidence}
    assert lines == {
        "pulli.s3_public_access_block": 1,
        "CKV_AWS_53": 7,
        "CKV_AWS_54": 8,
        "CKV_AWS_55": 9,
        "CKV_AWS_56": 10,
    }


def test_a_bucket_nobody_asked_for_brings_its_own_dots(library: Library) -> None:
    known = fixed(library, V7, intent())
    found = newcomers(library, V7, plan(bucket("logs"), bucket("access")), known)
    assert {dot.resource for dot in found} == {"aws_s3_bucket.access"}
    assert len(found) == 4


def test_a_check_without_a_control_is_advice(library: Library) -> None:
    findings = [finding(check, "aws_s3_bucket.logs", "fail") for check in ("CKV_AWS_18", "CKV_AWS_53", "CKV_AWS_70")]
    given = [(item.check, item.line) for item in advice(library, V7, findings, SECURE)]
    assert given == [("CKV_AWS_18", 1)]


def test_a_check_whose_control_is_not_in_the_benchmark_is_advice(library: Library) -> None:
    findings = [finding("pulli.kms_no_public_principal", "aws_kms_key.logs", "fail", "opa")]
    assert advice(library, V7, findings, "") == ()
    assert [item.check for item in advice(library, V5, findings, "")] == ["pulli.kms_no_public_principal"]


def test_the_key_of_confidential_data_has_its_dots_from_the_start(library: Library) -> None:
    dots = fixed(library, V7, intent("scans", sensitivity=Sensitivity.CONFIDENTIAL))
    assert [dot.control for dot in dots if dot.resource == "aws_kms_key.scans"] == [
        "kms-rotate-keys",
        "kms-no-public-principal",
    ]
