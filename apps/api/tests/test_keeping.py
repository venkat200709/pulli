from pulli import actions, hcl
from pulli.intake import File
from pulli.library import Library
from pulli.places import squeezed
from pulli.seal import Kolam
from pulli.stages.keeping import merged
from tests.desk import desk, with_answers
from tests.fakes import KMS, TLS, block, fenced
from tests.test_actions import NEAR

DATABASE = """resource "aws_db_instance" "orders" {
  identifier          = "orders-live"
  engine              = "postgres"
  publicly_accessible = true # for the old office
  storage_encrypted   = false

  timeouts {
    create = "60m"
  }
}"""


def test_only_the_setting_in_question_changes() -> None:
    answer = """resource "aws_db_instance" "orders" {
  identifier_prefix   = "orders-"
  engine              = "mysql"
  publicly_accessible = false
  storage_encrypted   = true
  multi_az            = true
}"""
    found = merged(DATABASE, answer, ["publicly_accessible", "multi_az"])
    wanted = DATABASE.replace("true # for", "false # for").removesuffix("}") + "  multi_az = true\n}"
    assert squeezed(found) == squeezed(wanted)


def test_an_answer_without_the_setting_changes_nothing() -> None:
    answer = 'resource "aws_db_instance" "orders" {\n  engine = "mysql"\n}'
    assert merged(DATABASE, answer, ["multi_az"]) == DATABASE


def test_inside_a_nested_block_the_neighbours_stay() -> None:
    mine = """resource "aws_instance" "web" {
  ami = "ami-1"

  root_block_device {
    volume_size = 200
    encrypted   = false
  }
}"""
    answer = """resource "aws_instance" "web" {
  ami = "ami-2"

  root_block_device {
    encrypted  = true
    kms_key_id = aws_kms_key.disk.arn
  }

  metadata_options {
    http_tokens = "required"
  }
}"""
    found = merged(mine, answer, ["encrypted", "http_tokens"])
    assert 'ami = "ami-1"' in found and "volume_size = 200" in found and "ami-2" not in found
    assert "encrypted  = true" in found and "encrypted   = false" not in found
    assert "kms_key_id" in found and 'http_tokens = "required"' in found
    assert found.count("root_block_device") == 1 and hcl.blocks(found)[0].closed


def test_a_rule_may_go_or_name_a_group_instead_of_everyone() -> None:
    mine = """resource "aws_security_group" "web" {
  name = "web"

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}"""
    kept = mine[: mine.rindex("  ingress")].rstrip() + "\n}"
    assert squeezed(merged(mine, kept.replace('"web"\n', '"other"\n'), ["cidr_block"])) == squeezed(kept)
    alone = """resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.web.id
  from_port         = 22
  cidr_ipv4         = "0.0.0.0/0"
}"""
    answer = alone.replace(
        'cidr_ipv4         = "0.0.0.0/0"', "referenced_security_group_id = aws_security_group.vpn.id"
    )
    assert squeezed(merged(alone, answer.replace("22", "23"), ["cidr_block"])) == squeezed(answer)


async def test_an_answer_that_changes_nothing_open_is_rejected(library: Library, kolam: Kolam) -> None:
    given = [File(name="main.tf", text=f"{block('')}\n\n{KMS}\n\n{TLS}\n")]
    answers = [fenced(block("", body='bucket = "other"'))] * 3
    result = await actions.fix(with_answers(desk(library, kolam), *answers), given)
    assert result.files == {} and all("changed nothing that is open" in said for said in result.rounds)


async def test_a_repair_leaves_the_rest_of_somebodys_code_alone(library: Library, kolam: Kolam) -> None:
    mine = 'resource "aws_s3_bucket" "logs" {\n  bucket = "team-logs-live"\n\n  tags = { Team = "web" }\n}'
    access = block("_public_access_block", body="bucket = aws_s3_bucket.logs.id")
    answer = fenced(f'resource "aws_s3_bucket" "logs" {{\n  bucket_prefix = "logs-"\n}}\n{access}')
    given = [File(name="main.tf", text=f"{mine}\n\n{KMS}\n\n{TLS}\n")]
    result = await actions.fix(with_answers(desk(library, kolam), answer), given)
    assert result.verdict and result.verdict.closed
    assert mine in result.files["main.tf"] and "bucket_prefix" not in result.files["main.tf"]
    assert "public_access_block" in result.files["main.tf"]


def test_a_block_on_one_line_is_repaired_as_well() -> None:
    mine = 'resource "aws_ebs_volume" "data" { encrypted = false }'
    answer = 'resource "aws_ebs_volume" "data" {\n  encrypted = true\n  size = 1\n}'
    assert squeezed(merged(mine, answer, ["encrypted"])) == squeezed(mine.replace("false", "true"))
    assert squeezed(merged(mine, answer, [])) == squeezed(mine)


async def test_code_that_terraform_refuses_keeps_what_was_right(library: Library, kolam: Kolam) -> None:
    mine = 'resource "aws_s3_bucket" "logs" {\n  bucket = "team-logs-live"\n  acll   = "BROKEN"\n}'
    answer = 'resource "aws_s3_bucket" "logs" {\n  bucket = "other"\n}'
    given = [File(name="main.tf", text="\n\n".join([mine, NEAR, KMS, TLS]))]
    result = await actions.fix(with_answers(desk(library, kolam), fenced(answer)), given)
    assert result.verdict and result.verdict.closed
    assert '"team-logs-live"' in result.files["main.tf"] and "acll" not in result.files["main.tf"]
