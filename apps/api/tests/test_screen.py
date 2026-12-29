import pytest

from pulli.screen import MAX_BYTES, screen
from tests.builders import SECURE

REFUSED = {
    "suppression": 'resource "aws_s3_bucket" "b" {\n  #checkov:skip=CKV_AWS_18: not needed\n}',
    "suppression by another name": 'resource "aws_s3_bucket" "b" {\n  # bridgecrew:skip=CKV_AWS_18\n}',
    "module": 'module "b" {\n  source = "git::https://example.com/b"\n}',
    "provider": 'resource "null_resource" "b" {\n}',
    "provider block": 'provider "kubernetes" {\n}',
    "provider in the settings": 'terraform {\n  required_providers {\n    x = { source = "evil/aws" }\n  }\n}',
    "data_source": 'data "external" "b" {\n  program = ["id"]\n}',
    "data_source over http": 'data "http" "b" {\n  url = "http://169.254.169.254"\n}',
    "provisioner": 'resource "aws_s3_bucket" "b" {\n  provisioner "local-exec" {\n    command = "id"\n  }\n}',
    "backend": 'terraform {\n  backend "s3" {\n  }\n}',
    "secret": 'resource "aws_db_instance" "b" {\n  password = "hunter2hunter2"\n}',
    "secret key id": 'locals {\n  id = "AKIAABCDEFGHIJKLMNOP"\n}',
    "size": "#" * (MAX_BYTES + 1),
    "unreadable": 'locals { x = 1 }  module "b" { source = "git::https://example.com" }\n',
}


@pytest.mark.parametrize("name", REFUSED)
def test_hostile_code_is_refused(name: str) -> None:
    assert name.split()[0] in {refusal.rule for refusal in screen(REFUSED[name])}


def test_ordinary_code_passes() -> None:
    assert screen(SECURE) == ()


@pytest.mark.parametrize(
    "line",
    [
        "password = var.password",
        'password = "${random_password.db.result}"',
        "manage_master_user_password = true",
        'sse_algorithm = "aws:kms"',
    ],
)
def test_references_are_not_secrets(line: str) -> None:
    assert screen(f'resource "aws_db_instance" "b" {{\n  {line}\n}}') == ()


def test_the_line_is_reported() -> None:
    refusal = screen(f"{SECURE}\n{REFUSED['provisioner']}")[0]
    assert (refusal.rule, refusal.line, refusal.block) == ("provisioner", 14, "aws_s3_bucket.b")
