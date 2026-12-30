from pathlib import Path

import pytest

from pulli import hcl
from pulli.folder import loaded, terraform_in, write_files
from pulli.intake import File, NotReadable, take_in
from pulli.mend import NotMended, mended
from pulli.places import Places, squeezed

BUCKET = 'resource "aws_s3_bucket" "logs" {\n  bucket_prefix = "logs-"\n}\n'


def test_a_folder_gives_its_terraform_and_nothing_else(tmp_path: Path) -> None:
    for name in ("main.tf", "b.tf", ".hidden.tf", "old.tf~", "readme.md", "x.tftest.hcl"):
        (tmp_path / name).write_text(BUCKET)
    (tmp_path / "modules.tf").mkdir()
    assert [file.name for file in terraform_in(tmp_path)] == ["b.tf", "main.tf"]


@pytest.mark.parametrize(
    "name",
    ["more.tf.json", "main.tofu", "a.tofu.json", "terraform.tfvars", "terraform.tfvars.json", "x.auto.tfvars"],
)
def test_a_file_that_terraform_reads_and_pulli_does_not_stops_the_check(tmp_path: Path, name: str) -> None:
    (tmp_path / "main.tf").write_text(BUCKET)
    (tmp_path / name).write_text("{}")
    assert loaded(name)
    with pytest.raises(NotReadable, match="Terraform reads"):
        terraform_in(tmp_path)


def test_a_link_is_not_followed(tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text(BUCKET)
    stack = tmp_path / "stack"
    stack.mkdir()
    (stack / "main.tf").symlink_to(secret)
    with pytest.raises(NotReadable, match="link"):
        terraform_in(stack)
    with pytest.raises(NotReadable, match="link"):
        write_files(stack, {"main.tf": "changed"})
    assert secret.read_text() == BUCKET


def test_a_folder_without_code_says_so(tmp_path: Path) -> None:
    with pytest.raises(NotReadable, match=r"no \.tf file"):
        terraform_in(tmp_path)
    with pytest.raises(NotReadable, match="no folder"):
        terraform_in(tmp_path / "none")
    (tmp_path / "main.tf").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(NotReadable, match="not a text file"):
        terraform_in(tmp_path)


MAIN = """terraform {
  required_version = ">= 1.9"
}

provider "aws" {
  region = "eu-west-1"
}

# The logs of the shop
resource "aws_s3_bucket" "logs" {
  bucket_prefix = "logs-"
  tags = {
      Team = "shop"
  }
}
"""
REST = """
variable "days" {
  default = 30
}


resource "aws_s3_bucket_versioning" "logs" {
  bucket = aws_s3_bucket.logs.id
  versioning_configuration {
    status = "Suspended"
  }
}
"""
FILES = [File(name="main.tf", text=MAIN), File(name="rest.tf", text=REST)]


def formatted(code: str) -> str:
    return code.replace("  tags = {\n      Team", "  tags          = {\n    Team")


def test_a_line_of_the_formatted_code_leads_to_the_file_it_came_from() -> None:
    code = formatted(take_in(FILES, repair=False).code)
    places = Places(FILES, code)
    for said, file in (("Team", "main.tf"), ('status = "Suspended"', "rest.tf"), ("default = 30", "rest.tf")):
        line = next(number for number, text in enumerate(code.split("\n"), 1) if said in text)
        found = places.of(line)
        assert found is not None and found.file == file
        original = next(item.text for item in FILES if item.name == file).split("\n")
        assert said in original[found.line - 1]
    comment = next(number for number, text in enumerate(code.split("\n"), 1) if "of the shop" in text)
    assert (found := places.of(comment)) and found.line == 9
    assert places.of(None) is None and places.of(10_000) is None
    assert places.block("aws_s3_bucket_versioning.logs") and places.block("aws_s3_bucket.none") is None


ACCESS = 'resource "aws_s3_bucket_public_access_block" "logs" {\n  bucket = aws_s3_bucket.logs.id\n}'
KEY = 'resource "aws_kms_key" "new" {\n  enable_key_rotation = true\n}'


def repaired(code: str) -> str:
    return hcl.splice(code.replace("Suspended", "Enabled"), f"{ACCESS}\n\n{KEY}")


def test_a_repair_changes_only_the_blocks_it_touched() -> None:
    before = take_in(FILES, repair=True).code
    changed = mended(FILES, before, repaired(formatted(before)))
    assert changed["main.tf"] == f"{MAIN.rstrip()}\n\n{ACCESS}\n"
    assert changed["rest.tf"] == f"{REST.replace('Suspended', 'Enabled').rstrip()}\n\n{KEY}\n"


def test_nothing_is_written_when_nothing_changed() -> None:
    before = take_in(FILES, repair=True).code
    assert mended(FILES, before, formatted(before)) == {}


def test_the_written_files_hold_what_was_proven() -> None:
    before = take_in(FILES, repair=True).code
    after = repaired(formatted(before)).replace("variable", "variable")
    changed = mended(FILES, before, after)
    texts = [File(name=file.name, text=changed.get(file.name, file.text)) for file in FILES]
    written = {item.address: squeezed(item.text) for item in hcl.blocks(take_in(texts, repair=False).code)}
    assert written == {item.address: squeezed(item.text) for item in hcl.blocks(after)}


def test_a_removed_block_goes_and_line_endings_stay() -> None:
    files = [File(name="main.tf", text=(BUCKET + "\n" + ACCESS + "\n").replace("\n", "\r\n"))]
    before = take_in(files, repair=True).code
    changed = mended(files, before, BUCKET)
    assert changed["main.tf"].strip().replace("\r\n", "\n") == BUCKET.strip()
    assert "\n" not in changed["main.tf"].replace("\r\n", "")


def test_a_masked_secret_is_never_written_back() -> None:
    secret = File(name="main.tf", text=BUCKET + 'resource "aws_db_instance" "a" {\n  password = "hunter22"\n}\n')
    before = take_in([secret], repair=True).code
    after = before.replace("logs-", "app-logs-").replace('password = "', 'password   ="')
    with pytest.raises(NotMended):
        mended([secret], before, after.replace("MASKED_BY_PULLI", "MASKED_BY_PULLI "))
