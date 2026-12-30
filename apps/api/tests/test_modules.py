from pathlib import Path

import pytest

from pulli import hcl
from pulli.actions import check
from pulli.folder import terraform_in
from pulli.intake import File, Given, NotReadable, split, take_in
from pulli.library import Library
from pulli.modules import apart, line_in, scoped, together
from pulli.places import Places
from pulli.sandbox import DockerSandbox
from pulli.screen import screen
from pulli.seal import Kolam
from tests.desk import desk

CALL = 'module "files" {\n  source = "../modules/store"\n  name   = "shop"\n}\n'
STORE = """terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 4.0"
    }
  }
}

variable "name" {
  type = string
}

module "key" {
  source = "../keys"
}

resource "aws_s3_bucket" "this" {
  bucket = var.name
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = module.key.arn
    }
  }
}
"""
KEYS = """resource "aws_kms_key" "this" {
  description         = "files"
  enable_key_rotation = false
}

output "arn" {
  value = aws_kms_key.this.arn
}
"""
FILES = [
    File(name="main.tf", text=CALL + 'resource "aws_sns_topic" "news" {\n  name = var.topic\n}\n'),
    File(name="variables.tf", text='variable "topic" {\n  type = string\n}\n'),
    File(name="terraform.tfvars", text='topic = "news"\n'),
    File(name="../modules/store/main.tf", text=STORE),
    File(name="../modules/keys/main.tf", text=KEYS),
]
KEY = "module.files.module.key.aws_kms_key.this"


def given(*files: File) -> Given:
    return take_in(files, False)


def changed(name: str, text: str) -> list[File]:
    return [File(name=file.name, text=text if file.name == name else file.text) for file in FILES]


def refused(files: list[File], ours: bool = False) -> str:
    return " ".join(item.message for item in screen(take_in(files, False).code, ours))


def test_modules_and_values_keep_their_place_and_their_lines() -> None:
    code = given(*FILES).code
    parts = apart(code)
    assert list(parts) == ["main.tf", "terraform.tfvars", "../modules/store/main.tf", "../modules/keys/main.tf"]
    assert together(parts) == code
    lines = code.split("\n")
    for name, text in parts.items():
        at = line_in(code, name, 3 if name.endswith(".tf") else 1)
        assert at and lines[at - 1] == text.split("\n")[2 if name.endswith(".tf") else 0]
    assert "required_providers" not in code


def test_a_module_is_known_by_the_way_it_is_called() -> None:
    code = given(*FILES).code
    found = {block.address for block in scoped(code)}
    assert {"module.files", "module.files.aws_s3_bucket.this", KEY, "aws_sns_topic.news"} <= found
    place = Places(FILES, code).block(KEY)
    assert place and (place.file, place.line) == ("../modules/keys/main.tf", 1)
    rotation = next(block for block in scoped(code) if block.address == KEY)
    where = Places(FILES, code).of(hcl.line_of(rotation, "enable_key_rotation"))
    assert where and (where.file, where.line) == ("../modules/keys/main.tf", 3)


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ("terraform-aws-modules/vpc/aws", "comes from elsewhere"),
        ("git::https://example.com/x.git", "comes from elsewhere"),
        ("${path.module}/../modules/store", "comes from elsewhere"),
        ("/etc", "comes from elsewhere"),
    ],
)
def test_a_module_from_elsewhere_is_refused(source: str, said: str) -> None:
    assert said in refused([File(name="main.tf", text=f'module "x" {{\n  source = "{source}"\n}}\n')])


def test_a_module_cannot_hide_what_the_screen_refuses() -> None:
    bad = STORE + 'data "external" "x" {\n  program = ["id"]\n}\n'
    assert "can run programs" in refused(changed("../modules/store/main.tf", bad))
    own = STORE + 'provider "aws" {\n  region = "eu-west-1"\n}\n'
    assert "picks its own provider" in refused(changed("../modules/store/main.tf", own))
    assert "MASKED" in given(*changed("terraform.tfvars", 'topic = "a"\ndb_password = "hunter22"\n')).code


@pytest.mark.parametrize(
    ("files", "said"),
    [
        (FILES[:4], "is not among these files"),
        (changed("../modules/keys/main.tf", 'module "again" {\n  source = "../store"\n}\n'), "calls itself"),
        ([File(name="main.tf", text='module "me" {\n  source = "./"\n}\n')], "calls itself"),
        ([File(name="main.tf", text=f'module "x" {{\n  source = "{"../" * 9}x"\n}}\n')], "does not read"),
        (FILES[3:], "no resource"),
    ],
)
def test_modules_that_do_not_add_up_are_turned_away(files: list[File], said: str) -> None:
    with pytest.raises(NotReadable, match=said):
        take_in(files, False)


def test_modules_that_multiply_without_end_are_turned_away() -> None:
    calls = "".join(f'module "m{at}" {{\n  source = "../b"\n}}\n' for at in range(12))
    files = [
        File(name="main.tf", text=calls),
        File(name="../b/main.tf", text=calls.replace("../b", "../c")),
        File(name="../c/main.tf", text=KEYS),
    ]
    with pytest.raises(NotReadable, match="more than 100 modules"):
        take_in(files, False)


def test_a_comment_cannot_move_code_out_of_sight() -> None:
    open_door = 'resource "aws_s3_bucket_policy" "open" {\n  bucket = "x"\n}\n'
    for name in ("../x/main.tf", "x/main.tf", "terraform.tfvars", "a.auto.tfvars"):
        text = f"{KEYS}\n# file: {name}\n{open_door}"
        code = given(File(name="main.tf", text=text)).code
        assert list(apart(code)) == ["main.tf"] and "aws_s3_bucket_policy.open" in {it.address for it in scoped(code)}
        assert list(split(code)) == ["main.tf"]
        assert [item.rule for item in screen(text, True)] == ["unreadable"]
    inside = changed("../modules/keys/main.tf", f"{KEYS}\n# file: other.tf\n{open_door}")
    assert "module.files.module.key.aws_s3_bucket_policy.open" in {it.address for it in scoped(given(*inside).code)}


def test_a_stack_with_modules_is_checked_and_not_repaired() -> None:
    with pytest.raises(NotReadable, match="repairs plain stacks"):
        take_in(FILES, True)


def laid_out(home: Path, files: list[File]) -> Path:
    stack = home / "shop"
    for file in files:
        path = stack / file.name
        path.parent.mkdir(parents=True, exist_ok=True)
        stack.mkdir(exist_ok=True)
        path.write_text(file.text)
    return stack


def test_a_folder_brings_its_modules_along(tmp_path: Path) -> None:
    (tmp_path / "shop").mkdir()
    stack = laid_out(tmp_path, FILES)
    (tmp_path / "modules/store/terraform.tfvars").write_text('name = "ignored by terraform"\n')
    assert {file.name for file in terraform_in(stack)} == {file.name for file in FILES}


def test_a_module_outside_the_repository_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "shop").mkdir()
    stack = laid_out(tmp_path, FILES)
    (stack / ".git").mkdir()
    with pytest.raises(NotReadable, match="outside this repository"):
        terraform_in(stack)
    (stack / ".git").rmdir()
    (tmp_path / "modules/keys").rename(tmp_path / "elsewhere")
    (tmp_path / "modules/keys").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(NotReadable, match="no module in"):
        terraform_in(stack)


@pytest.mark.sandbox
async def test_what_a_module_opens_is_found_at_its_line(docker: DockerSandbox, library: Library, kolam: Kolam) -> None:
    result = await check(desk(library, kolam, sandbox=docker), FILES)
    assert result.verdict
    states = {(item.resource, item.control): item for item in result.verdict.checks}
    assert states[KEY, "kms-rotate-keys"].state == "open"
    place = states[KEY, "kms-rotate-keys"].place
    assert place and (place.file, place.line) == ("../modules/keys/main.tf", 3)
    bucket = "module.files.aws_s3_bucket.this"
    assert states[bucket, "s3-encrypt-with-managed-key"].state == "holds"
    assert states[bucket, "s3-block-public-access"].state == "open"
    assert not result.verdict.repairable
