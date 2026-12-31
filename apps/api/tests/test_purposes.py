import pytest

from pulli import hcl
from pulli.intent import Extra, IntentSpec, Network, Sensitivity, Server
from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.stages.check import check
from pulli.stages.extend import completed, finished, with_lookups
from pulli.stages.flows import with_asked_stages, with_its_loads, with_its_rollout
from pulli.stages.notice import Beyond
from pulli.stages.phrases import kinds_said
from pulli.stages.purposes import comes_in, days_kept, gaps, keeps_a_secret, meant
from pulli.stages.understand import with_free_names, with_more
from pulli.stages.validate import validate

LOGIN, IMAGE = "Users should be able to sign up and log in to our app", "Run our Docker image as a public web service"
PICTURES, SHIELD = (
    "Resize every picture that somebody uploads to our bucket",
    "Block bad traffic to our API with a firewall",
)
RELEASE, REPORTS = "Developers push code and it is built", "A data warehouse for our reports, loaded from a bucket"
ROLLOUT = "Developers push code and it is built and put on the servers by itself"
ORDERS, SITE = "A REST API with Lambda that saves orders", "A static website for our shop with a CDN in front of it"
BASE = IntentSpec(
    title="base",
    resources=(Network(name="main", purpose="network"), Server(name="web", purpose="web")),
    sensitivity=Sensitivity.INTERNAL,
    region="us-east-1",
)


@pytest.mark.parametrize(
    ("request_text", "kinds"),
    [
        (LOGIN, ["aws_cognito_user_pool"]),
        ("A server that developers log in to with SSH", []),
        ("Send welcome emails to new customers from our domain", ["aws_sesv2_email_identity"]),
        ("Send an email when a job of our users fails", []),
        (IMAGE, ["aws_ecs_cluster", "aws_lb"]),
        ("A repository for our Docker images", []),
        ("Run containers on Kubernetes", []),
        (SHIELD, ["aws_wafv2_web_acl"]),
        ("Block bad traffic to our website with a firewall", ["aws_wafv2_web_acl", "aws_lb"]),
        ("Protect our static website with a firewall", ["aws_wafv2_web_acl", "aws_cloudfront_distribution"]),
        ("A server with a firewall that only lets port 443 in", []),
        (REPORTS, ["aws_redshift_cluster"]),
        ("Keep the password of the database somewhere safe", ["aws_secretsmanager_secret"]),
        ("A password policy with 14 characters", []),
        (RELEASE, ["aws_codepipeline"]),
        (ROLLOUT, ["aws_codepipeline", "aws_codedeploy_deployment_group"]),
        (PICTURES, ["aws_lambda_function"]),
        (ORDERS, ["aws_apigatewayv2_api"]),
        ("A Lambda function that calls the API of our partner", []),
        ("A static website for our shop", ["aws_cloudfront_distribution"]),
        ("Collect the logs of all our servers in one place", ["aws_cloudwatch_log_group"]),
        ("A bucket for the pictures that users upload", []),
    ],
)
def test_a_purpose_names_what_serves_it(request_text: str, kinds: list[str]) -> None:
    assert [kind for kind, _ in meant(request_text)] == kinds


def test_what_a_purpose_needs_and_pulli_does_not_build_is_named() -> None:
    assert gaps("Keep the password somewhere safe and change it every month") == ["a secret that changes by itself"]
    assert gaps(PICTURES) == []


def test_a_safe_place_for_a_password_is_no_password_policy() -> None:
    assert keeps_a_secret("Keep the database password somewhere safe")
    assert not keeps_a_secret("Keep our accounts safe with strong passwords, stored nowhere")


@pytest.mark.parametrize(
    ("request_text", "found"),
    [
        (PICTURES, True),
        ("A function that runs when a file is uploaded to the bucket", True),
        ("A function that uploads files to a bucket", False),
        ("A bucket for the files that our users upload", False),
    ],
)
def test_files_that_arrive_set_work_off(request_text: str, found: bool) -> None:
    assert comes_in(request_text) is found


async def quiet(step: str, seconds: float) -> None:
    return None


def built(library: Library, request: str, *more: str, bucket: bool = False, base: str = "") -> str:
    before = base or library.patterns.network()
    before = hcl.splice(before, library.examples.of("aws_s3_bucket", "files")) if bucket else before
    kinds = list(dict.fromkeys([*(kind for kind, _ in kinds_said(request)), *more]))
    plan = [block.address for block in hcl.blocks(before)]
    name = "shop" if not base else f"part_{len(plan)}"
    asked = Beyond(tuple(Extra(type=kind, name=name, asked="words") for kind in kinds))
    extras = with_free_names(library, [], plan, with_more(request, asked)).extras
    code = before
    for extra in extras:
        code = hcl.splice(code, library.examples.of(extra.type, extra.name, plan))
    return with_lookups(library, finished(completed(library, before, code), extras, request, before))


def test_an_uploaded_picture_starts_the_function(library: Library) -> None:
    code = built(library, PICTURES, bucket=True)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    notice = blocks["aws_s3_bucket_notification.files"]
    assert "aws_lambda_function.shop.arn" in notice and 'filter_prefix = "uploads/"' in notice
    assert "aws_s3_bucket.files.arn" in blocks["aws_lambda_permission.shop_from_files"]
    assert "s3:PutObject" in blocks["aws_iam_role_policy.shop_may"]


def test_a_container_stands_behind_its_load_balancer(library: Library) -> None:
    code = built(library, IMAGE)
    blocks = {block.labels[0]: block.text for block in hcl.blocks(code)}
    service, target = blocks["aws_ecs_service"], blocks["aws_lb_target_group"]
    assert "container_port = 80" in service and "aws_lb_target_group.shop" in service
    assert '"ip"' in target and '"HTTPS"' not in target
    assert "containerPort = 80" in blocks["aws_ecs_task_definition"]
    assert '"HTTPS"' in blocks["aws_lb_listener"]
    assert "internal                   = false" in blocks["aws_lb"] or "internal = false" in blocks["aws_lb"]
    assert "aws_subnet.main_public_b.id" in blocks["aws_lb"] and '"0.0.0.0/0"' in code
    assert (
        "= true"
        in built(library, "Run our Docker image as an internal web service", "aws_lb").split('"aws_lb"')[1][:200]
    )


def test_a_firewall_is_tied_to_what_it_guards(library: Library) -> None:
    code = built(library, SHIELD, "aws_api_gateway_rest_api")
    tie = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_wafv2_web_acl_association")
    assert "aws_api_gateway_stage.shop.arn" in tie.text
    site = built(library, "Protect our static website with a firewall")
    assert "web_acl_id" in site and '"CLOUDFRONT"' in site
    assert '"REGIONAL"' in built(library, "Protect our static website with a firewall in eu-west-1")


def test_a_pipeline_may_start_its_build(library: Library) -> None:
    code = built(library, RELEASE)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    project = next(text for address, text in blocks.items() if address.startswith("aws_codebuild_project."))
    assert project.count('type = "CODEPIPELINE"') == 2 and "github" not in project
    assert "codebuild:StartBuild" in code and "s3:GetObjectVersion" in code


def test_a_data_warehouse_may_read_the_files_it_loads(library: Library) -> None:
    code = built(library, REPORTS, bucket=True)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    assert "aws_iam_role.shop_loads.arn" in blocks["aws_redshift_cluster.shop"]
    assert "aws_s3_bucket.files.arn" in blocks["aws_iam_role_policy.shop_loads_files"]


@pytest.mark.parametrize(
    ("request_text", "days"),
    [("keep them for a year", 365), ("kept for 100 days", 120), ("for two weeks", 14), ("keep them", None)],
)
def test_logs_are_kept_as_long_as_asked(request_text: str, days: int | None) -> None:
    assert days_kept(request_text) == days


@pytest.mark.parametrize("kind", ["aws_apigatewayv2_api", "aws_api_gateway_rest_api"])
def test_an_api_calls_its_function(library: Library, kind: str) -> None:
    code = built(library, "The function answers", kind, "aws_lambda_function")
    function = next(block.address for block in hcl.blocks(code) if block.labels[0] == "aws_lambda_function")
    assert f"{function}.invoke_arn" in code and '"MOCK"' not in code and '"AWS_IAM"' in code
    allowed = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_lambda_permission")
    assert f"{kind}.shop.execution_arn" in allowed.text


def test_a_site_reads_its_bucket(library: Library) -> None:
    code = built(library, SITE, bucket=True)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    site = next(text for address, text in blocks.items() if address.startswith("aws_cloudfront_distribution."))
    assert "aws_s3_bucket.files.bucket_regional_domain_name" in site
    policy = blocks["aws_s3_bucket_policy.files"]
    assert "cloudfront.amazonaws.com" in policy and '"aws:SourceArn"' in policy and "DenyInsecureTransport" in policy
    assert "aws_kms_key.files_files.arn" in blocks["aws_s3_bucket_server_side_encryption_configuration.files"]
    assert "cloudfront.amazonaws.com" in blocks["aws_kms_key.files_files"]


def test_workers_may_use_the_network_and_load_images(library: Library) -> None:
    code = built(library, "A Kubernetes cluster with three workers", "aws_eks_cluster")
    held = [block.text for block in hcl.blocks(code) if block.labels[0] == "aws_iam_role_policy_attachment"]
    assert sum("aws_iam_role.shop_nodes.name" in text for text in held) == 3
    assert any("AmazonEKS_CNI_Policy" in text for text in held)


def test_what_is_built_goes_to_the_servers(library: Library) -> None:
    code = built(library, ROLLOUT, base=library.patterns.stack(BASE))
    blocks = {block.labels[0]: block.text for block in hcl.blocks(code) if block.kind == "resource"}
    assert 'provider        = "CodeDeploy"' in blocks["aws_codepipeline"].replace("provider = ", "provider        = ")
    assert blocks["aws_codepipeline"].count('"built"') == 2
    assert "Rollout" in blocks["aws_instance"] and "Rollout" in blocks["aws_codedeploy_deployment_group"]
    assert "codedeploy:CreateDeployment" in code and "aws_iam_role_policy" in blocks


def test_a_rollout_that_the_model_wrote_gets_what_it_lacks(library: Library) -> None:
    before = library.patterns.stack(BASE)
    release = library.examples.of("aws_codepipeline", "shop")
    stage = """  stage {
    name = "Deploy"
    action {
      provider        = "CodeDeploy"
      input_artifacts = ["build"]
    }
  }
}"""
    release = release.rsplit("}", 1)[0] + stage
    group = library.examples.of("aws_codedeploy_deployment_group", "servers").split("\n\n", 2)[2]
    group = group.replace("aws_iam_role.servers.arn", "aws_iam_role.shop.arn")
    code = hcl.splice(before, f"{release}\n\n{group}")
    code = finished(completed(library, before, code), (), ROLLOUT, before)
    blocks = {block.address: block.text for block in hcl.blocks(code)}
    assert blocks["aws_codepipeline.shop"].count('["build"]') == 2
    assert "aws_iam_role.servers.arn" in blocks["aws_codedeploy_deployment_group.servers"]
    assert "AWSCodeDeployRole" in blocks["aws_iam_role_policy_attachment.servers"]
    assert "Rollout" in blocks["aws_instance.web"]


def test_a_stage_that_nobody_asked_for_goes(library: Library) -> None:
    code = library.examples.of("aws_codepipeline", "shop")
    more = (
        code.rstrip().removesuffix("}")
        + '  stage {\n    name = "Deploy"\n    action {\n      provider = "Lambda"\n    }\n  }\n}'
    )
    fresh = {"aws_codepipeline.shop"}
    assert '"Lambda"' not in with_asked_stages(more, "Build our code", fresh)
    assert '"Lambda"' in with_asked_stages(more, "Build our Lambda function", fresh)


def test_a_backup_copies_what_stands_beside_it(library: Library) -> None:
    code = built(
        library, "A backup plan for our database", "aws_backup_plan", base=library.patterns.database("orders", "main")
    )
    chosen = next(block for block in hcl.blocks(code) if block.labels[0] == "aws_backup_selection")
    assert "[aws_db_instance.orders.arn]" in chosen.text


def test_a_login_comes_with_the_client_of_the_app(library: Library) -> None:
    pool = hcl.blocks(library.examples.of("aws_cognito_user_pool", "shop"))[0]
    found = [block.address for block in hcl.blocks(completed(library, "", pool.text))]
    assert found == ["aws_cognito_user_pool.shop", "aws_cognito_user_pool_client.shop"]


@pytest.mark.sandbox
async def test_what_serves_these_purposes_plans_and_opens_nothing(docker: DockerSandbox, library: Library) -> None:
    code = built(library, SITE, bucket=True, base=library.patterns.stack(BASE))
    for request, more in (
        (REPORTS, ()),
        (ORDERS, ("aws_lambda_function",)),
        ("A backup plan for our servers", ("aws_backup_plan",)),
        (IMAGE, ()),
        (SHIELD, ("aws_api_gateway_rest_api",)),
        (ROLLOUT, ()),
        (PICTURES, ()),
        (LOGIN, ()),
    ):
        code = built(library, request, *more, base=code)
    found = await validate(docker, "us-east-1", code, quiet)
    assert not found.problems and found.plan
    judged = await check(docker, library, library.default_benchmark, BASE, (), found.code, found.plan, quiet)
    assert not [item for item in judged.newcomer_results if item.state == "open"] and not judged.judged.losses


def test_a_rollout_to_containers_stays_as_it_was_written(library: Library) -> None:
    code = "\n\n".join(
        library.examples.of(kind, "web", ()).replace('"CodeBuild"', '"CodeDeployToECS"')
        for kind in ("aws_codepipeline", "aws_codedeploy_deployment_group")
    )
    fresh = {block.address for block in hcl.blocks(code)}
    assert with_its_rollout(code, fresh).count("CodeDeployToECS") == code.count("CodeDeployToECS") > 0


def test_a_load_balancer_loads_no_warehouse(library: Library) -> None:
    bucket = 'resource "aws_s3_bucket" "files" {}'
    code = f"{library.examples.of('aws_redshift_cluster', 'web', ())}\n\n{bucket}\n"
    fresh = {block.address for block in hcl.blocks(code)}
    assert with_its_loads(code, "A warehouse, a bucket and a load balancer", fresh) == code
    assert "iam_roles" in with_its_loads(code, "A warehouse that loads files from a bucket", fresh)
