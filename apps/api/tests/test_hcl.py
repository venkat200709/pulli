from hypothesis import given
from hypothesis import strategies as st

from pulli import hcl

TRICKY = """# resource "aws_s3_bucket" "commented" {
/* data "http" "x" { */
resource "aws_s3_bucket" "logs" {
  tags = { note = "a } brace and ${upper("x}")}" }
}

resource "aws_s3_bucket_policy" "logs" {
  policy = <<EOT
{ "Statement": [ "}" ]
EOT
}
"""


def addresses(code: str) -> list[str]:
    return [block.address for block in hcl.blocks(code)]


def test_braces_in_strings_comments_and_heredocs_do_not_split_blocks() -> None:
    assert addresses(TRICKY) == ["aws_s3_bucket.logs", "aws_s3_bucket_policy.logs"]
    assert all(block.closed for block in hcl.blocks(TRICKY))


def test_a_block_may_have_a_digit_in_its_name() -> None:
    [block] = hcl.blocks('resource "aws_emr_cluster" "a" {\n  ec2_attributes {\n    x = 1\n  }\n}\n')
    assert [inner.kind for inner in hcl.blocks(block.text[block.text.index("\n") : -1])] == ["ec2_attributes"]


def test_an_unclosed_block_is_reported() -> None:
    assert [block.closed for block in hcl.blocks('resource "a" "b" {\n  x = 1\n')] == [False]


def test_lines_are_counted_from_one() -> None:
    first, second = hcl.blocks(TRICKY)
    assert (first.line, first.last_line, second.line) == (3, 5, 7)


def test_splice_replaces_by_address_and_appends_the_rest() -> None:
    changed = hcl.splice(TRICKY, 'resource "aws_s3_bucket" "logs" {\n}\nresource "aws_kms_key" "logs" {\n}\n')
    assert addresses(changed) == ["aws_s3_bucket.logs", "aws_s3_bucket_policy.logs", "aws_kms_key.logs"]
    assert "a } brace" not in changed
    assert "EOT" in changed


def test_splice_with_no_blocks_changes_nothing_but_space() -> None:
    assert hcl.splice(TRICKY, "I cannot help with that.") == TRICKY


def test_line_of_finds_attributes_blocks_and_json_keys() -> None:
    code = 'data "x" "y" {\n  principals {\n  }\n  Condition = {}\n  "Sid" = 1\n}'
    block = hcl.blocks(code)[0]
    assert [hcl.line_of(block, key) for key in ("Principal", "condition", "Sid", "absent")] == [2, 4, 5, None]


def test_a_longer_name_is_not_a_mention() -> None:
    block = hcl.blocks('resource "p" "q" {\n  bucket = aws_s3_bucket.logs_old.id\n}')[0]
    assert not hcl.mentions(block, "aws_s3_bucket.logs")
    assert hcl.mentions(block, "aws_s3_bucket.logs_old")


def test_around_follows_a_policy_document() -> None:
    code = """resource "aws_s3_bucket" "logs" {
}
resource "aws_s3_bucket" "other" {
}
data "aws_iam_policy_document" "tls" {
}
resource "aws_s3_bucket_policy" "logs" {
  bucket = aws_s3_bucket.logs.id
  policy = data.aws_iam_policy_document.tls.json
}
"""
    near = [block.address for block in hcl.around(code, "aws_s3_bucket.logs")]
    assert near == ["aws_s3_bucket.logs", "data.aws_iam_policy_document.tls", "aws_s3_bucket_policy.logs"]


names = st.from_regex(r"\A[a-z][a-z0-9_]{0,8}\Z")
stacks = st.lists(names, unique=True, max_size=6).map(
    lambda found: "\n".join(f'resource "aws_s3_bucket" "{name}" {{\n  x = "{name}"\n}}\n' for name in found)
)


@given(stacks, stacks)
def test_splice_never_loses_a_block(before: str, change: str) -> None:
    after = addresses(hcl.splice(before, change))
    assert set(after) == set(addresses(before)) | set(addresses(change))
    assert len(after) == len(set(after))


@given(st.text(max_size=300))
def test_any_text_can_be_scanned(text: str) -> None:
    for block in hcl.blocks(text):
        assert text[block.start : block.end] == block.text
