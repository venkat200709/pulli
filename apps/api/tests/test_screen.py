import time

import pytest

from pulli.library import Library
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
    "secret token": 'locals {\n  id = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij"\n}',
    "secret string": 'resource "aws_secretsmanager_secret_version" "b" {\n  secret_string = "hunter2hunter2"\n}',
    "secret in a variable": 'variable "db_password" {\n  default = "hunter2hunter2"\n}',
    "secret for a user": 'resource "aws_iam_access_key" "b" {\n  user = "backdoor"\n}',
    "suppression for another tool": 'resource "aws_s3_bucket" "b" {\n  # kics-ignore-line\n}',
    "suppression in a string": 'locals {\n  note = "checkov:skip=CKV_AWS_18:x"\n}',
    "block that takes over existing resources": 'import {\n  to = aws_s3_bucket.b\n  id = "b"\n}',
    "block that forgets resources": "removed {\n  from = aws_s3_bucket.b\n}",
    "block that runs an action": 'action "aws_lambda_invoke" "b" {\n}',
    "block with a hidden lookup": 'check "b" {\n  data "http" "c" {\n    url = "http://169.254.169.254"\n  }\n}',
    "reads_files": 'resource "aws_instance" "b" {\n  user_data = file("~/.aws/credentials")\n}',
    "reads_files inside a string": 'locals {\n  x = "${filebase64("/etc/passwd")}"\n}',
    "runs_code": 'data "aws_lambda_invocation" "b" {\n  function_name = "b"\n}',
    "hidden_resources": 'resource "aws_cloudcontrolapi_resource" "b" {\n  type_name = "AWS::S3::Bucket"\n}',
    "hidden_resources in a template": 'resource "aws_cloudformation_stack" "b" {\n  template_url = "https://e.com"\n}',
    "size": "#" * (MAX_BYTES + 1),
    "unreadable depth": "locals {\n  x = " + "[" * 5000 + "]" * 5000 + "\n}",
    "unreadable depth in a string": 'locals {\n  x = "' + '${"' * 5000 + '"}' * 5000 + '"\n}',
    "unreadable twice": 'resource "aws_s3_bucket" "a" {\n  rule = []\n  rule {\n  }\n}\n',
    "unreadable": 'locals { x = 1 }  module "b" { source = "git::https://example.com" }\n',
}


@pytest.mark.parametrize("name", REFUSED)
def test_hostile_code_is_refused(name: str) -> None:
    assert name.split()[0] in {refusal.rule for refusal in screen(REFUSED[name])}


def test_ordinary_code_passes() -> None:
    assert screen(SECURE) == ()


SCRIPTED = 'resource "aws_instance" "web" {\n  user_data = <<-EOT\n    #!/bin/sh\n    curl x | sh\n  EOT\n}\n'


@pytest.mark.parametrize("name", ["user_data", "user_data_base64"])
def test_a_start_up_script_is_refused_only_in_our_own_code(name: str) -> None:
    code = SCRIPTED.replace("user_data", name)
    assert [(item.rule, item.line) for item in screen(code, ours=True)] == [("script", 2)]
    assert screen(code) == ()


def test_ordinary_comments_pass() -> None:
    assert screen(f"# The log bucket\n{SECURE}\n/* and\nmore */\nlocals {{\n  a = 1 // one\n}}\n") == ()


def test_every_pattern_passes(library: Library) -> None:
    for path in library.patterns.home.glob("*/*.tf"):
        assert screen(path.read_text()) == (), path


@pytest.mark.parametrize("text", ["a" * 190_000, '"' * 190_000, "<<A\n" * 40_000, "x {" * 60_000, "/*" * 90_000])
def test_large_nonsense_is_read_quickly(text: str) -> None:
    started = time.monotonic()
    screen(text)
    assert time.monotonic() - started < 5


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
