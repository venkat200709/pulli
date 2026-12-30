from hypothesis import given
from hypothesis import strategies as st

from pulli import hcl
from pulli.library import Library
from pulli.stages.fitting import corrected, fitted, own_settings
from pulli.stages.write import _records

DATABASE = """resource "aws_db_instance" "orders" {
  engine = "postgres"
  tags = {
    multi_az = "no"
  }
  publicly_accessible=true # for now
  vpc_security_group_ids = [
    aws_security_group.db.id,
  ]
}"""
BUCKETS = """resource "aws_s3_bucket" "shop" {
  for_each = toset(["a", "b"])
}

resource "aws_s3_bucket_policy" "mine" {
  for_each = aws_s3_bucket.shop
  bucket   = each.value.id
}
"""


def test_settings_are_read_at_the_top_of_a_block_only() -> None:
    found = {name: DATABASE[start:end].strip() for name, (start, end) in hcl.settings(DATABASE).items()}
    assert list(found) == ["engine", "tags", "publicly_accessible", "vpc_security_group_ids"]
    assert found["publicly_accessible"] == "true"
    assert found["vpc_security_group_ids"].endswith("]")


def test_a_setting_is_replaced_or_added_and_the_rest_stays() -> None:
    changed = corrected(DATABASE, [{"publicly_accessible": "false"}, {"multi_az": "true"}])
    assert "publicly_accessible=false # for now" in changed
    assert '    multi_az = "no"' in changed
    assert changed.endswith("  multi_az = true\n}")
    assert "aws_security_group.db.id" in changed


@given(st.sampled_from(["true", '"a}b"', "[1, 2]", "{ a = 1 }"]), st.sampled_from(["engine", "tags", "fresh"]))
def test_a_changed_block_is_still_one_whole_block(value: str, name: str) -> None:
    [block] = hcl.blocks(corrected(DATABASE, [{name: value}]))
    start, end = hcl.settings(block.text)[name]
    assert block.closed
    assert block.text[start:end].strip() == value


def test_only_a_control_about_the_resource_itself_becomes_a_setting(library: Library) -> None:
    def own(slug: str, address: str) -> dict[str, str] | None:
        return own_settings(library.controls[slug], library.snippet(slug, address.split(".")[1]), address)

    assert own("rds-two-zones", "aws_db_instance.orders") == {"multi_az": "true"}
    assert own("s3-block-public-access", "aws_s3_bucket.logs") is None
    assert own("cloudtrail-encrypt-with-kms", "aws_cloudtrail.audit") is None


def test_a_pattern_follows_a_resource_that_exists_many_times(library: Library) -> None:
    pattern = library.snippet("s3-require-tls", "shop")
    made = hcl.blocks(fitted(pattern, hcl.blocks(BUCKETS), "aws_s3_bucket.shop"))
    assert [block.address for block in made] == [
        "aws_s3_bucket_public_access_block.shop",
        "aws_s3_bucket_policy.mine",
    ]
    assert all("for_each = aws_s3_bucket.shop\n" in block.text for block in made)
    assert "aws_s3_bucket.shop." not in made[1].text
    counted = BUCKETS.replace('for_each = toset(["a", "b"])', "count = 2")
    [first, _] = hcl.blocks(fitted(pattern, hcl.blocks(counted)[:1], "aws_s3_bucket.shop"))
    assert "count = length(aws_s3_bucket.shop)\n" in first.text
    assert "aws_s3_bucket.shop[count.index].id" in first.text


def test_a_bucket_that_receives_logs_gets_the_example_that_fits_it(library: Library) -> None:
    slug = "s3-encrypt-with-managed-key"
    logging = 'resource "aws_s3_bucket_logging" "x" {\n  target_bucket = aws_s3_bucket.in.id\n}'
    near = hcl.blocks(f'resource "aws_s3_bucket" "in" {{\n}}\nresource "aws_s3_bucket" "in2" {{\n}}\n{logging}\n')
    (told,), addresses = _records(library, [slug], library.default_benchmark, near, "aws_s3_bucket.in")
    assert 'sse_algorithm = "AES256"' in told and "aws:kms" not in told
    assert addresses == ["aws_s3_bucket_server_side_encryption_configuration.in"]
    (told,), _ = _records(library, [slug], library.default_benchmark, near, "aws_s3_bucket.in2")
    assert 'sse_algorithm = "aws:kms"' in told
