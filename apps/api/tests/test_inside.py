import pytest

from pulli import hcl
from pulli.intent import Database, Extra, IntentSpec, Network, Sensitivity
from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.screen import screen
from pulli.stages.check import check
from pulli.stages.extend import completed, finished, with_one_for_each_bucket
from pulli.stages.inside import goes_inside, with_a_zone_for_each
from pulli.stages.notice import Beyond
from pulli.stages.prove import is_there
from pulli.stages.systems import image, with_system
from pulli.stages.understand import with_a_record
from pulli.stages.validate import validate

FUNCTION, BUILD = "aws_lambda_function", "aws_codebuild_project"
BASE = IntentSpec(
    title="base",
    resources=(Network(name="main", purpose="network"), Database(name="orders", purpose="orders")),
    sensitivity=Sensitivity.INTERNAL,
    region="us-east-1",
)


async def quiet(step: str, seconds: float) -> None:
    return None


@pytest.mark.parametrize(
    ("request_", "kinds", "wanted"),
    [
        ("A Lambda function inside the VPC", {FUNCTION}, {FUNCTION}),
        ("A function that reads from the Postgres database", {FUNCTION, "aws_db_instance"}, {FUNCTION}),
        ("AWS CodeBuild Project, AWS VPC, AWS Security Group", {BUILD}, {BUILD}),
        ("A function that resizes images from a bucket", {FUNCTION}, set()),
        (
            "A server in a VPC with a security group. A function cleans up",
            {FUNCTION, "aws_instance"},
            set(),
        ),
    ],
)
def test_it_is_known_what_runs_inside_the_network(request_: str, kinds: set[str], wanted: set[str]) -> None:
    assert goes_inside(request_, kinds) == wanted


def test_a_function_inside_the_network_reaches_the_database(library: Library) -> None:
    network = library.patterns.network()
    database = library.patterns.database("orders", "main")
    function = library.examples.of(FUNCTION, "report", ["aws_vpc.main"])
    before = hcl.splice(network, database)
    wish = Extra(type=FUNCTION, name="report", asked="a function")
    code = finished(hcl.splice(before, function), [wish], "A function that reads the orders database", before)
    here = {block.address: block.text for block in hcl.blocks(code)}
    assert "aws_subnet.main_private_a.id" in here["aws_lambda_function.report"]
    assert "aws_security_group.report.id" in here["aws_vpc_security_group_ingress_rule.orders_from_report"]
    assert "AWSLambdaVPCAccessExecutionRole" in here["aws_iam_role_policy_attachment.report_network"]
    assert finished(code, [wish], "A function that reads the orders database", before) == code


def test_what_the_model_wrote_about_the_network_is_replaced(library: Library) -> None:
    before = hcl.splice(library.patterns.network(), library.patterns.database("orders", "main"))
    function = library.examples.of(FUNCTION, "report", ["aws_vpc.main"]).rstrip("}\n")
    theirs = "vpc_config {\n    subnet_ids = []\n    security_group_ids = [aws_security_group.orders.id]\n  }\n}"
    wish = Extra(type=FUNCTION, name="report", asked="a function")
    code = finished(hcl.splice(before, f"{function}\n\n  {theirs}"), [wish], "A function", before)
    [block] = [block for block in hcl.blocks(code) if block.address == "aws_lambda_function.report"]
    assert block.text.count("vpc_config") == 1 and "aws_security_group.orders" not in block.text
    assert "aws_iam_role_policy_attachment.report_network" in {block.address for block in hcl.blocks(code)}
    own = 'resource "aws_security_group" "builds" {\n  vpc_id = aws_vpc.main.id\n}'
    wish = Extra(type=BUILD, name="tests", asked="a build")
    build = hcl.splice(library.examples.of(BUILD, "tests", ["aws_vpc.main"]), own)
    said = "A build project inside the VPC that never reaches the internet"
    code = finished(hcl.splice(library.patterns.network(), build), [wish], said, library.patterns.network())
    rule = next(block.text for block in hcl.blocks(code) if "egress_rule" in block.labels[0])
    assert "aws_security_group.builds.id" in rule and "aws_vpc.main.cidr_block" in rule


def test_three_brokers_get_a_third_zone(library: Library) -> None:
    network = library.patterns.network()
    cluster = library.examples.of("aws_msk_cluster", "events", ["aws_vpc.main"])
    code = hcl.splice(network, cluster).replace("number_of_broker_nodes = 2", "number_of_broker_nodes = 3")
    done = with_a_zone_for_each(code, {"aws_msk_cluster.events"})
    assert "aws_subnet.main_private_c.id]" in done and '"10.20.12.0/24"' in done and ".names[2]" in done
    five = code.replace("number_of_broker_nodes = 3", "number_of_broker_nodes = 5")
    assert "number_of_broker_nodes = 6" in with_a_zone_for_each(five, {"aws_msk_cluster.events"})


def test_an_address_comes_with_what_ties_it_to_the_server(library: Library) -> None:
    server = 'resource "aws_lightsail_instance" "blog" {\n  name = "blog"\n}'
    code = completed(library, "", f'{server}\n\nresource "aws_lightsail_static_ip" "front" {{\n  name = "front"\n}}\n')
    tie = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_lightsail_static_ip_attachment")
    assert "aws_lightsail_static_ip.front.name" in tie.text and "aws_lightsail_instance.blog.name" in tie.text


@pytest.mark.parametrize(
    ("request_", "owner", "name"),
    [
        ("A server with Ubuntu 22.04", "099720109477", "ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"),
        ("An Ubuntu machine", "099720109477", "ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"),
        ("A Windows Server 2019 instance", "amazon", "Windows_Server-2019-English-Full-Base-*"),
        ("A Debian 13 server", "136693071363", "debian-13-amd64-*"),
    ],
)
def test_a_server_runs_the_system_somebody_names(library: Library, request_: str, owner: str, name: str) -> None:
    code = (library.patterns.home / "aws_instance/part.tf").read_text()
    done = with_system(code, request_)
    assert f'owners      = ["{owner}"]' in done and f'"{name}"' in done
    assert image("A server with maintenance windows on Amazon Linux 2023") is None
    assert with_system(code, "A server") == code


def test_a_zone_beside_a_site_gets_its_record() -> None:
    zone, site = (Extra(type=kind, name="x", asked="x") for kind in ("aws_route53_zone", "aws_cloudfront_distribution"))
    assert [item.type for item in with_a_record(Beyond((zone, site))).extras][-1] == "aws_route53_record"
    assert with_a_record(Beyond((zone,))) == Beyond((zone,))


@pytest.mark.sandbox
async def test_what_is_put_inside_plans_and_opens_nothing(docker: DockerSandbox, library: Library) -> None:
    base = hcl.splice(library.patterns.network(), library.patterns.database("orders", "main"))
    request = (
        "A function and a CodeBuild project inside the VPC, on Ubuntu 24.04. The function reads the orders database"
    )
    kinds = (FUNCTION, BUILD, "aws_msk_cluster", "aws_autoscaling_group", "aws_launch_template")
    code = base
    for at, kind in enumerate(kinds):
        code = hcl.splice(code, library.examples.of(kind, f"part_{at}", ["aws_vpc.main"]))
    code = code.replace("number_of_broker_nodes = 2", "number_of_broker_nodes = 3")
    wishes = [Extra(type=kind, name=f"part_{at}", asked="x") for at, kind in enumerate(kinds)]
    code = with_system(finished(code, wishes, request, base), request)
    assert code.count("vpc_config {") == 2 and code.count("ubuntu-noble") == 1 and "main_private_c.id]" in code
    assert not list(screen(code, True))
    found = await validate(docker, "us-east-1", code, quiet)
    assert not found.problems and found.plan
    judged = await check(docker, library, library.default_benchmark, BASE, (), found.code, found.plan, quiet)
    assert not [item for item in judged.newcomer_results if item.state == "open"] and not judged.judged.losses


def test_a_build_keeps_its_results_in_the_bucket(library: Library) -> None:
    bucket = library.examples.of("aws_s3_bucket", "results", [])
    build = library.examples.of(BUILD, "tests", [])
    wish = Extra(type=BUILD, name="tests", asked="a build")
    code = finished(hcl.splice(bucket, build), [wish], "A build project that stores its results in a bucket", bucket)
    here = {block.address: block.text for block in hcl.blocks(code)}
    assert "location = aws_s3_bucket.results.bucket" in here["aws_codebuild_project.tests"]
    assert "s3:PutObject" in here["aws_iam_role_policy.tests_keeps"]
    assert "NO_ARTIFACTS" in finished(hcl.splice(bucket, build), [wish], "A build and a bucket for photos", bucket)


def test_a_fixed_address_belongs_to_the_only_server(library: Library) -> None:
    before = 'resource "aws_instance" "web" {\n  associate_public_ip_address = true\n}\n'
    address = 'resource "aws_eip" "front" {\n  domain = "vpc"\n}\n'
    assert "instance = aws_instance.web.id" in completed(library, before, before + address)
    way = 'resource "aws_nat_gateway" "way" {\n  allocation_id = aws_eip.front.id\n}\n'
    assert "instance = aws_instance.web.id" not in completed(library, before, before + address + way)
    inside = before.replace("true", "false")
    assert "instance =" not in completed(library, inside, inside + address)


def test_a_bucket_keeps_its_versions_only_once(library: Library) -> None:
    line = 'resource "aws_s3_bucket_versioning" "{}" {{\n  bucket = aws_s3_bucket.{}.id\n}}\n'
    rule = "depends_on = [aws_s3_bucket_versioning.copies, aws_s3_bucket_versioning.copies_second]\n"
    code = line.format("logs", "logs") + line.format("copies", "logs") + line.format("copies_second", "other")
    fresh = {"aws_s3_bucket_versioning.copies", "aws_s3_bucket_versioning.copies_second"}
    found = with_one_for_each_bucket(code + rule, fresh)
    assert found.count("resource ") == 2 and '"copies"' not in found
    assert "[aws_s3_bucket_versioning.logs, aws_s3_bucket_versioning.copies_second]" in found


def test_a_function_in_the_network_is_not_left_out() -> None:
    code = 'resource "aws_lambda_function" "jobs" {\n  role = "s3"\n  vpc_config {\n  }\n}\n'
    assert is_there("lambda vpc", code)
    assert not is_there("lambda s3", code) and not is_there("lambda queue", code)


def test_a_function_names_its_own_package() -> None:
    code = 'resource "aws_lambda_function" "new_orders" {\n  filename = "resize.zip"\n}\n'
    assert 'filename = "new-orders.zip"' in finished(code, [], "")
    assert "resize.zip" in finished(code, [], "", code)
