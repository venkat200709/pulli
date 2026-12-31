from pulli import hcl, trust
from pulli.intent import Extra
from pulli.library import Library
from pulli.stages.extend import completed, ready, with_room
from pulli.stages.roles import with_roles, with_trust

JOB = """resource "aws_glue_job" "nightly" {
  name     = "nightly"
  role_arn = "arn:aws:iam::123456789012:role/glue"
}
"""
SERVER = 'Service = "ec2.amazonaws.com"'


def role(name: str = "reader") -> str:
    return (
        f'resource "aws_iam_role" "{name}" {{\n'
        "  assume_role_policy = jsonencode({\n"
        f"    Statement = [{{ Principal = {{ {SERVER} }} }}]\n"
        "  })\n}\n"
    )


def test_a_role_that_nobody_gave_becomes_a_real_one(library: Library) -> None:
    code = with_roles(JOB, "Run a nightly Glue job", ())
    assert "role_arn = aws_iam_role.nightly.arn" in code and "123456789012" not in code
    assert trust.of_kind("aws_glue_job") in code


def test_a_role_that_the_request_gives_stays() -> None:
    request = "Run a Glue job with the role arn:aws:iam::123456789012:role/glue"
    assert with_roles(JOB, request, ()) == JOB
    assert with_roles(JOB, "Run a Glue job", {"aws_glue_job.nightly"}) == JOB


def test_a_role_trusts_who_uses_it() -> None:
    use = 'resource "aws_eks_fargate_profile" "web" {\n  pod_execution_role_arn = aws_iam_role.reader.arn\n}\n'
    assert '"eks-fargate-pods.amazonaws.com"' in with_trust(f"{role()}\n{use}")
    server = 'resource "aws_iam_instance_profile" "web" {\n  role = aws_iam_role.reader.name\n}\n'
    assert with_trust(f"{role()}\n{server}") == f"{role()}\n{server}"


def test_the_request_says_whom_a_role_is_for() -> None:
    assert trust.in_request("A role for a Lambda function. It reads a table.") == "lambda.amazonaws.com"
    assert trust.in_request("A role that glue.amazonaws.com may take") == "glue.amazonaws.com"
    assert trust.in_request("A role for the web server") is None
    assert trust.in_request("A Lambda function. A role for people.") is None


def test_a_second_network_has_its_own_range(library: Library) -> None:
    base = library.patterns.network()
    code = ready(library, base, [Extra(type="aws_vpc", name="partner", asked="a second VPC")])
    assert "aws_vpc.partner" in [block.address for block in hcl.blocks(code)]
    assert '"10.20.0.0/16"' in code and '"10.30.0.0/16"' in code


def test_a_part_that_lives_in_a_network_brings_one(library: Library) -> None:
    text = library.examples.of("aws_db_subnet_group", "data")
    addresses = {block.address for block in hcl.blocks(completed(library, "", text))}
    assert {"aws_vpc.main", "aws_subnet.main_private_a", "aws_subnet.main_private_b"} <= addresses


def test_a_fast_disk_gets_the_room_it_needs() -> None:
    code = 'resource "aws_db_instance" "orders" {\n  allocated_storage = 20\n  storage_type      = "io1"\n}\n'
    assert "allocated_storage = 100" in with_room(code)
    assert with_room(code.replace("io1", "gp3")) == code.replace("io1", "gp3")
