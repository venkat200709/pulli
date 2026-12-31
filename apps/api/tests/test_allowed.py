import pytest

from pulli.assembly import tools
from pulli.repair_rule import Corrected, Problem
from pulli.settings import Settings
from pulli.stages.allowed import allowed, changed, corrected, nearest, shaped
from pulli.stages.validate import Validated

PROVIDER = tools(Settings()).library.provider


def fixed(code: str, summary: str, line: int, detail: str = "", request: str = "") -> str | None:
    problem = Problem(stage="validate", summary=summary, detail=detail, line=line)
    return allowed(PROVIDER, code, [problem], "eu-west-1", request)


DAX = """resource "aws_dax_cluster" "cache" {
  cluster_name                     = "cache"
  iam_role_arn                     = aws_iam_role.cache.arn
  node_type                        = "dax.t3.small"
  replication_factor               = 1
  cluster_endpoint_encryption_type = "ENCRYPTED"
}
"""


def test_a_value_that_encrypts_never_becomes_none() -> None:
    said = 'expected cluster_endpoint_encryption_type to be one of ["NONE" "TLS"], got ENCRYPTED'
    assert fixed(DAX, said, 6) == DAX.replace('"ENCRYPTED"', '"TLS"')


def test_the_nearest_allowed_value_is_taken() -> None:
    assert nearest("Enabled", ["ENABLED", "DISABLED"]) == "ENABLED"
    assert nearest("V1", ["V_1"]) == "V_1"
    assert nearest("DirectInternetAccess", ["Platform", "Vpc"]) is None


def test_an_optional_setting_with_a_value_like_nothing_allowed_goes() -> None:
    code = 'resource "aws_sqs_queue" "jobs" {\n  name                = "jobs"\n  deduplication_scope = "PUBLIC"\n}\n'
    said = 'expected deduplication_scope to be one of ["messageGroup" "queue"], got PUBLIC'
    assert fixed(code, said, 3) == code.replace('  deduplication_scope = "PUBLIC"\n', "")


def test_a_name_gets_the_letters_that_its_kind_takes() -> None:
    code = 'resource "aws_neptune_parameter_group" "own" {\n  family = "neptune1.3"\n  name   = "own_group"\n}\n'
    said = 'only lowercase alphanumeric characters and hyphens allowed in "name"'
    assert fixed(code, said, 3) == code.replace("own_group", "own-group")


def test_a_number_moves_into_its_range() -> None:
    code = 'resource "aws_sqs_queue" "jobs" {\n  delay_seconds = 5000\n}\n'
    said = "expected delay_seconds to be in the range (0 - 900), got 5000"
    assert fixed(code, said, 2) == code.replace("5000", "900")


def test_what_the_request_says_word_for_word_is_not_dropped() -> None:
    code = 'resource "aws_sns_topic" "news" {\n  kms_master_key_id = "alias/ours"\n}\n'
    said = '"kms_master_key_id" (alias/ours) is an invalid ARN: arn: invalid prefix'
    assert fixed(code, said, 2, request="with the key alias/ours") is None
    assert fixed(code, said, 2) == 'resource "aws_sns_topic" "news" {\n}\n'


def test_a_missing_role_is_filled_and_an_unknown_one_leaves_the_code_alone() -> None:
    code = 'resource "aws_iam_role" "cache" {\n}\n\nresource "aws_dax_cluster" "cache" {\n  cluster_name = "cache"\n}\n'
    said = 'The argument "iam_role_arn" is required, but no definition was found.'
    assert "iam_role_arn = aws_iam_role.cache.arn" in (fixed(code, "Missing required argument", 4, said) or "")
    other = 'The argument "node_type" is required, but no definition was found.'
    assert fixed(code, "Missing required argument", 4, other) is None


def test_settings_that_the_provider_does_not_know_go_before_terraform_runs() -> None:
    code = 'resource "aws_sqs_queue" "jobs" {\n  name  = "jobs"\n  speed = "fast"\n}\n'
    assert shaped(PROVIDER, code) == 'resource "aws_sqs_queue" "jobs" {\n  name  = "jobs"\n}\n'
    assert shaped(PROVIDER, code, {"aws_sqs_queue.jobs"}) == code


def test_a_tested_block_is_never_touched() -> None:
    problem = Problem(stage="validate", summary='expected x to be one of ["NONE" "TLS"], got ENCRYPTED', line=6)
    assert allowed(PROVIDER, DAX, [problem], "eu-west-1", "", {"aws_dax_cluster.cache"}) is None


def test_what_was_corrected_is_named() -> None:
    after = DAX.replace('"ENCRYPTED"', '"TLS"').replace('  node_type                        = "dax.t3.small"\n', "")
    assert set(changed(DAX, after)) == {
        Corrected(address="aws_dax_cluster.cache", setting="node_type", kept=False),
        Corrected(address="aws_dax_cluster.cache", setting="cluster_endpoint_encryption_type", kept=True),
    }


@pytest.mark.anyio
async def test_corrections_stop_when_they_stop_helping() -> None:
    asked: list[str] = []

    async def attempt(code: str) -> Validated:
        asked.append(code)
        problem = Problem(stage="validate", summary="Something nobody can correct", line=2)
        return Validated(code=code, plan=None, problems=(problem,))

    result = await corrected(PROVIDER, DAX, (), "", "eu-west-1", attempt)
    assert len(asked) == 1 and result.problems and not result.corrected


def test_a_setting_that_aws_calls_old_stays() -> None:
    code = 'resource "aws_s3_bucket_versioning" "a" {\n  expected_bucket_owner = "111122223333"\n  owner = "me"\n}\n'
    assert "expected_bucket_owner" in shaped(PROVIDER, code) and '"me"' not in shaped(PROVIDER, code)


def test_a_wrong_value_deep_inside_costs_only_the_smallest_block_around_it() -> None:
    auth = '    auth {\n      type     = "OAUTH"\n      resource = "GITHUB"\n    }\n'
    code = f'resource "aws_codebuild_project" "b" {{\n  secondary_sources {{\n    type = "GITHUB"\n{auth}  }}\n}}\n'
    said = '"secondary_sources.0.auth.0.resource" (GITHUB) is an invalid ARN: arn: invalid prefix'
    assert fixed(code, said, 1) == code.replace(auth, "")


def test_a_value_deep_in_a_part_is_found_without_its_line() -> None:
    code = 'resource "aws_budgets_budget" "own" {\n  budget_type = "COST"\n  notification {\n'
    code += '    threshold_type    = "ACTUAL"\n    notification_type = "ACTUAL"\n  }\n}\n'
    said = 'expected threshold_type to be one of ["PERCENTAGE" "ABSOLUTE_VALUE"], got ACTUAL'
    assert fixed(code, said, 1) == code.replace('threshold_type    = "ACTUAL"', 'threshold_type    = "PERCENTAGE"')
