from pulli import hcl
from pulli.library import Library
from pulli.stages.rights import with_rights

BUCKET = 'resource "aws_s3_bucket" "files" {\n}\n'


def rights(library: Library, request: str, beside: str = BUCKET) -> str:
    code = hcl.splice(beside, library.examples.of("aws_lambda_function", "resize"))
    found = with_rights(code, request, {"aws_lambda_function.resize"})
    return next((block.text for block in hcl.blocks(found) if block.labels[-1:] == ("resize_may",)), "")


def test_a_function_may_do_only_what_the_request_says(library: Library) -> None:
    text = rights(library, "A function that reads the files in the bucket")
    assert "s3:GetObject" in text and "s3:PutObject" not in text
    assert "s3:PutObject" in rights(library, "A function that writes a report into the bucket")
    assert '"${aws_s3_bucket.files.arn}/*"' in text


def test_the_key_of_a_bucket_comes_with_the_bucket(library: Library) -> None:
    key = 'resource "aws_kms_key" "files" {\n}\n'
    link = 'resource "aws_s3_bucket_server_side_encryption_configuration" "files" {\n'
    link += "  bucket = aws_s3_bucket.files.id\n  key    = aws_kms_key.files.arn\n}\n"
    text = rights(library, "It reads the files", f"{BUCKET}\n{key}\n{link}")
    assert "kms:Decrypt" in text and "aws_kms_key.files.arn" in text


def test_a_bucket_for_records_is_left_alone(library: Library) -> None:
    trail = 'resource "aws_cloudtrail" "calls" {\n  s3_bucket_name = aws_s3_bucket.files.id\n}\n'
    assert not rights(library, "It reads the files", f"{BUCKET}\n{trail}")


def test_code_without_an_added_function_stays_as_it_is(library: Library) -> None:
    code = hcl.splice(BUCKET, library.examples.of("aws_lambda_function", "resize"))
    assert with_rights(code, "It reads the files", ()) == code
