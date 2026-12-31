import re
from collections.abc import Collection

from pulli import hcl
from pulli.stages.keeping import items
from pulli.stages.purposes import comes_in
from pulli.stages.rights import keys_of
from pulli.stages.wiring import BALANCERS, LISTENER, TARGETS, TIMES

FUNCTION, BUCKET, NOTICE = "aws_lambda_function", "aws_s3_bucket", "aws_s3_bucket_notification"
PERMISSION, SERVICE, TASK = "aws_lambda_permission", "aws_ecs_service", "aws_ecs_task_definition"
SHIELD, SHIELDED, SITE = "aws_wafv2_web_acl", "aws_wafv2_web_acl_association", "aws_cloudfront_distribution"
PIPELINE, PROJECT, WAREHOUSE = "aws_codepipeline", "aws_codebuild_project", "aws_redshift_cluster"
API, REST, CONTROL = "aws_apigatewayv2_api", "aws_api_gateway_rest_api", "origin_access_control_id"
NODES_NEED = {
    "work": "AmazonEKSWorkerNodePolicy",
    "network": "AmazonEKS_CNI_Policy",
    "images": "AmazonEC2ContainerRegistryPullOnly",
}
COMMON_STEPS = {"CodeBuild", "CodeCommit", "CodeDeploy", "CodeStarSourceConnection", "GitHub", "Manual", "S3"}
BACKED_UP = (
    "aws_db_instance",
    "aws_dynamodb_table",
    "aws_ebs_volume",
    "aws_efs_file_system",
    "aws_instance",
    "aws_rds_cluster",
)
INCOMING = r"upload|incoming|original|source|input|raw"
WRITES_BACK = r"\b(?:resiz|convert|thumbnail|compress|transcod|shrink|watermark|writ|stor|sav|put|keep)\w*"
FOLDER = "uploads/"
LOADS = r"\b(?:load(?![ -]?balanc)\w*|import\w*|cop(?:y|ie[sd])|fill\w*)\b"
ANOTHER_REGION = r"\b(?!us-east-1)(?:us|eu|ap|sa|ca|me|af|il)-[a-z]+-\d\b"


def _of(blocks: list[hcl.Block], *kinds: str) -> list[hcl.Block]:
    return [block for block in blocks if block.kind == "resource" and block.type in kinds]


def _changed(code: str, block: hcl.Block, text: str) -> str:
    return code[: block.start] + text + code[block.end :]


def _with_block(text: str, block: str) -> str:
    return f"{text.rstrip().removesuffix('}').rstrip()}\n\n{block}\n}}"


def _role_of(block: hcl.Block) -> str | None:
    found = re.search(r"\baws_iam_role\.([\w-]+)\.", block.text)
    return found[1] if found else None


def _policy(role: str, name: str, statements: list[tuple[list[str], str]]) -> str:
    listed = "\n".join(
        "      {\n"
        '        Effect   = "Allow"\n'
        f"        Action   = [{', '.join(f'"{action}"' for action in actions)}]\n"
        f"        Resource = {place}\n      }},"
        for actions, place in statements
    )
    return (
        f'resource "aws_iam_role_policy" "{role}_{name}" {{\n  role = aws_iam_role.{role}.id\n\n'
        f'  policy = jsonencode({{\n    Version = "2012-10-17"\n    Statement = [\n{listed}\n    ]\n  }})\n}}'
    )


def with_a_trigger(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    functions = [it for it in _of(blocks, FUNCTION) if it.address in fresh]
    buckets, notices = _of(blocks, BUCKET), _of(blocks, NOTICE)
    if len(functions) != 1 or not buckets:
        return code
    function = functions[0]
    told = [it for it in notices if hcl.mentions(it, function.address)]
    asked = comes_in(request) and not notices and not re.search(TIMES, request, re.IGNORECASE)
    if not told and not asked:
        return code
    named = [it for it in buckets if told and hcl.mentions(told[0], it.address)]
    bucket = next(iter(named or [it for it in buckets if re.search(INCOMING, it.labels[1])] or buckets))
    source = [it for it in _of(blocks, PERMISSION) if hcl.mentions(it, function.address)]
    name = source[0].labels[1] if source else f"{function.labels[1]}_from_{bucket.labels[1]}"
    parts: list[str] = []
    if not source:
        parts.append(
            f'resource "{PERMISSION}" "{name}" {{\n  statement_id = "FilesThatArrive"\n'
            f'  action = "lambda:InvokeFunction"\n  function_name = {function.address}.function_name\n'
            f'  principal = "s3.amazonaws.com"\n  source_arn = {bucket.address}.arn\n}}'
        )
    if not told:
        again = len(buckets) == 1 and re.search(WRITES_BACK, request, re.IGNORECASE)
        folder = f'    filter_prefix = "{FOLDER}"\n' if again else ""
        parts.append(
            f'resource "{NOTICE}" "{bucket.labels[1]}" {{\n  bucket = {bucket.address}.id\n\n'
            f"  lambda_function {{\n    lambda_function_arn = {function.address}.arn\n"
            f'    events = ["s3:ObjectCreated:*"]\n{folder}  }}\n\n  depends_on = [{PERMISSION}.{name}]\n}}'
        )
    return hcl.splice(code, "\n\n".join(parts)) if parts else code


def with_its_service(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    services = [it for it in _of(blocks, SERVICE) if it.address in fresh and "load_balancer" not in it.text]
    targets = [it for it in _of(blocks, TARGETS) if it.address in fresh]
    listeners = [it for it in _of(blocks, LISTENER) if targets and hcl.mentions(it, targets[0].address)]
    if len(services) != 1 or len(targets) != 1 or not listeners:
        return code
    service, target = services[0], targets[0]
    task = next((it for it in _of(blocks, TASK) if hcl.mentions(service, it.address)), None)
    named = re.search(r'\bname\s*=\s*"([^"$]+)"[^\]]*?\bimage\b', task.text) if task else None
    port = re.search(r"\bcontainerPort\s*=\s*(\d+)", task.text) if task else None
    if task is None or named is None or port is None:
        return code
    number = "80" if "/nginx:" in task.text else port[1]
    plain = "HTTPS" if number == "443" else "HTTP"
    tie = (
        f"  load_balancer {{\n    target_group_arn = {target.address}.arn\n"
        f'    container_name = "{named[1]}"\n    container_port = {number}\n  }}\n\n'
        f"  depends_on = [{listeners[0].address}]"
    )
    texts = {
        service.address: _with_block(service.text, tie),
        task.address: task.text.replace(port[0], port[0].replace(port[1], number)),
        target.address: hcl.with_setting(
            hcl.with_setting(re.sub(r'(\bprotocol\s*=\s*)"HTTPS?"', rf'\1"{plain}"', target.text), "port", number),
            "target_type",
            '"ip"',
        ),
    }
    for block in reversed(blocks):
        if block.address in texts:
            code = _changed(code, block, texts[block.address])
    return code


def with_its_shield(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    shields = [it for it in _of(blocks, SHIELD) if it.address in fresh]
    if len(shields) != 1 or any(hcl.mentions(it, shields[0].address) for it in blocks if it is not shields[0]):
        return code
    shield, doors = shields[0], _of(blocks, *BALANCERS, "aws_api_gateway_stage", "aws_appsync_graphql_api")
    sites = [it for it in _of(blocks, SITE) if it.address in fresh]
    if doors:
        return hcl.splice(
            code,
            f'resource "{SHIELDED}" "{shield.labels[1]}" {{\n  resource_arn = {doors[0].address}.arn\n'
            f"  web_acl_arn = {shield.address}.arn\n}}",
        )
    if len(sites) == 1 and not re.search(ANOTHER_REGION, request):
        texts = {
            sites[0].address: hcl.with_setting(sites[0].text, "web_acl_id", f"{shield.address}.arn"),
            shield.address: shield.text.replace('"REGIONAL"', '"CLOUDFRONT"'),
        }
        for block in reversed(blocks):
            code = _changed(code, block, texts[block.address]) if block.address in texts else code
    return code


def with_asked_stages(code: str, request: str, fresh: Collection[str]) -> str:
    for pipeline in reversed([it for it in _of(hcl.blocks(code), PIPELINE) if it.address in fresh]):
        text = pipeline.text
        for item in reversed(items(text)):
            body = text[item.start : item.end]
            provider = re.search(r'\bprovider\s*=\s*"(\w+)"', body)
            named = provider and (provider[1] in COMMON_STEPS or provider[1].lower() in request.lower())
            if item.name == "stage" and provider and not named:
                text = text[: item.start].rstrip() + "\n" + text[item.end :].lstrip("\n")
        code = _changed(code, pipeline, text)
    return code


def _with_a_rollout(text: str, app: str, group: str) -> str:
    if "CodeDeploy" in text:
        steps = [item for item in items(text) if item.name == "stage"]
        build = next((it for it in steps if "CodeBuild" in text[it.start : it.end]), None)
        last = next((it for it in steps if '"CodeDeploy"' in text[it.start : it.end]), None)
        given = re.search(r'\binput_artifacts\s*=\s*\["([^"]+)"\]', text[last.start : last.end]) if last else None
        body = text[build.start : build.end] if build else ""
        if not given or not build or f'output_artifacts = ["{given[1]}"]' in re.sub(r" +", " ", body):
            return text
        made = f'\n      output_artifacts = ["{given[1]}"]'
        body = re.sub(r"\s*\boutput_artifacts\s*=\s*\[[^\]]*\]", "", body)
        body = re.sub(r"(\binput_artifacts\s*=\s*\[[^\]]*\])", lambda it: it[1] + made, body, count=1)
        return text[: build.start] + body + text[build.end :]
    built = re.sub(r"(\binput_artifacts\s*=\s*\[[^\]]*\])", r'\1\n      output_artifacts = ["built"]', text, count=1)
    done = built if "output_artifacts" in text and built != text else text
    step = (
        '  stage {\n    name = "Deploy"\n\n    action {\n      name = "Deploy"\n      category = "Deploy"\n'
        '      owner = "AWS"\n      provider = "CodeDeploy"\n      version = "1"\n      input_artifacts = ["built"]\n\n'
        f"      configuration = {{\n        ApplicationName = {app}.name\n"
        f"        DeploymentGroupName = {group}.deployment_group_name\n      }}\n    }}\n  }}"
    )
    return _with_block(done, step)


def with_its_rollout(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    pipelines = [it for it in _of(blocks, PIPELINE) if it.address in fresh]
    groups = [it for it in _of(blocks, "aws_codedeploy_deployment_group") if it.address in fresh]
    app = re.search(r"\baws_codedeploy_app\.[\w-]+", groups[0].text) if groups else None
    if len(pipelines) != 1 or len(groups) != 1 or app is None or "codedeploy:CreateDeployment" in code:
        return code
    pipeline, group, role = pipelines[0], groups[0], _role_of(pipelines[0])
    servers = _of(blocks, "aws_instance")
    name = re.search(r'\bvalue\s*=\s*"([^"$]+)"', group.text)
    texts = {pipeline.address: _with_a_rollout(pipeline.text, app[0], group.address)}
    if name and servers and not any("tags" in hcl.settings(it.text) for it in servers):
        texts[group.address] = re.sub(r'\bkey(\s*)=\s*"Name"', r'key\1= "Rollout"', group.text)
        texts |= {it.address: hcl.with_setting(it.text, "tags", f'{{ Rollout = "{name[1]}" }}') for it in servers}
    for block in reversed(blocks):
        code = _changed(code, block, texts[block.address]) if block.address in texts else code
    actions = ["codedeploy:CreateDeployment", "codedeploy:GetDeployment", "codedeploy:RegisterApplicationRevision"]
    actions += ["codedeploy:GetApplicationRevision", "codedeploy:GetDeploymentConfig"]
    places = f'[{app[0]}.arn, {group.address}.arn, "arn:aws:codedeploy:*:*:deploymentconfig:*"]'
    parts = [_policy(role, "rollout", [(sorted(actions), places)])] if role else []
    buckets = [it for it in _of(blocks, BUCKET) if hcl.mentions(pipeline, it.address)]
    profiles = {it.address: _role_of(it) for it in _of(blocks, "aws_iam_instance_profile")}
    for server in servers:
        own = next((held for profile, held in profiles.items() if held and hcl.mentions(server, profile)), None)
        files = [(["s3:GetObject", "s3:GetObjectVersion"], f'"${{{it.address}.arn}}/*"') for it in buckets]
        files += [(["kms:Decrypt"], f"{key}.arn") for it in buckets for key in keys_of(blocks, it.address)]
        if own and files:
            parts.append(_policy(own, "rollout", files))
    return hcl.splice(code, "\n\n".join(dict.fromkeys(parts)))


def with_its_copies(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    for chosen in reversed([it for it in _of(blocks, "aws_backup_selection") if it.address in fresh]):
        kept = [f"{it.address}.arn" for it in _of(blocks, *BACKED_UP)]
        if kept and "resources" not in hcl.settings(chosen.text):
            code = _changed(code, chosen, hcl.with_setting(chosen.text, "resources", f"[{', '.join(kept)}]"))
    return code


def with_its_build(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    for pipeline in [it for it in _of(blocks, PIPELINE) if it.address in fresh]:
        role, buckets = _role_of(pipeline), [it for it in _of(blocks, BUCKET) if hcl.mentions(pipeline, it.address)]
        projects = [it for it in _of(blocks, PROJECT) if hcl.mentions(pipeline, it.address) and it.address in fresh]
        rights: list[tuple[list[str], str]] = []
        for project in projects:
            text = project.text
            for item in reversed(items(text)):
                if item.nested and item.name in {"source", "artifacts"}:
                    text = text[: item.start] + f'{item.name} {{\n    type = "CODEPIPELINE"\n  }}\n' + text[item.end :]
            now = next(it for it in hcl.blocks(code) if it.address == project.address)
            code = _changed(code, now, text)
            rights.append((["codebuild:BatchGetBuilds", "codebuild:StartBuild"], f"{project.address}.arn"))
            own = _role_of(project)
            if own and buckets and f'"{own}_artifacts"' not in code:
                files = [(["s3:GetObject", "s3:PutObject"], f'"${{{it.address}.arn}}/*"') for it in buckets]
                keys = dict.fromkeys(key for it in buckets for key in keys_of(blocks, it.address))
                files += [(["kms:Decrypt", "kms:GenerateDataKey"], f"{key}.arn") for key in keys]
                code = hcl.splice(code, _policy(own, "artifacts", files))
        for bucket in buckets:
            rights.append((["s3:GetBucketVersioning"], f"{bucket.address}.arn"))
            rights.append((["s3:GetObjectVersion"], f'"${{{bucket.address}.arn}}/*"'))
            rights += [
                (["kms:Decrypt", "kms:GenerateDataKey"], f"{key}.arn") for key in keys_of(blocks, bucket.address)
            ]
        if role and rights and f'"{role}_builds"' not in code:
            code = hcl.splice(code, _policy(role, "builds", rights))
    return code


def with_its_loads(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    stores = [it for it in _of(blocks, WAREHOUSE) if it.address in fresh and "iam_roles" not in it.text]
    buckets = _of(blocks, BUCKET)
    if len(stores) != 1 or not buckets or not re.search(LOADS, request, re.IGNORECASE):
        return code
    label = f"{stores[0].labels[1]}_loads"
    rights = [(["s3:ListBucket"], f"{it.address}.arn") for it in buckets]
    rights += [(["s3:GetObject"], f'"${{{it.address}.arn}}/*"') for it in buckets]
    keys = dict.fromkeys(key for it in buckets for key in keys_of(blocks, it.address))
    rights += [(["kms:Decrypt"], f"{key}.arn") for key in keys]
    code = _changed(code, stores[0], hcl.with_setting(stores[0].text, "iam_roles", f"[aws_iam_role.{label}.arn]"))
    role = (
        f'resource "aws_iam_role" "{label}" {{\n  name_prefix = "{label.replace("_", "-")[:30]}-"\n'
        '  assume_role_policy = jsonencode({\n    Version = "2012-10-17"\n    Statement = [{\n'
        '      Effect = "Allow"\n      Principal = { Service = "redshift.amazonaws.com" }\n'
        '      Action = "sts:AssumeRole"\n    }]\n  })\n}'
    )
    return hcl.splice(code, f"{role}\n\n{_policy(label, 'files', rights)}")


def _called_by(function: str, name: str, api: str) -> str:
    return (
        f'resource "{PERMISSION}" "{name}" {{\n  statement_id = "CallsOfTheApi"\n'
        f'  action = "lambda:InvokeFunction"\n  function_name = {function}.function_name\n'
        f'  principal = "apigateway.amazonaws.com"\n  source_arn = "${{{api}.execution_arn}}/*"\n}}'
    )


def with_its_calls(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    functions = [it for it in _of(blocks, FUNCTION) if it.address in fresh]
    apis = [it for it in _of(blocks, API, REST) if it.address in fresh]
    if len(functions) != 1 or len(apis) != 1:
        return code
    function, api = functions[0].address, apis[0]
    name = f"{functions[0].labels[1]}_from_{api.labels[1]}"
    parts: list[str] = []
    if not any("apigateway.amazonaws.com" in it.text and hcl.mentions(it, function) for it in _of(blocks, PERMISSION)):
        parts.append(_called_by(function, name, api.address))
    if api.type == API and not _of(blocks, f"{API[:-4]}_integration"):
        label = api.labels[1]
        parts.append(
            f'resource "{API[:-4]}_integration" "{label}" {{\n  api_id = {api.address}.id\n'
            f'  integration_type = "AWS_PROXY"\n  integration_uri = {function}.invoke_arn\n'
            f'  payload_format_version = "2.0"\n}}'
        )
        parts.append(
            f'resource "{API[:-4]}_route" "{label}" {{\n  api_id = {api.address}.id\n  route_key = "$default"\n'
            f'  authorization_type = "AWS_IAM"\n  target = "integrations/${{{API[:-4]}_integration.{label}.id}}"\n}}'
        )
    ways = [it for it in _of(blocks, f"{REST[:-9]}_integration") if '"MOCK"' in it.text and it.address in fresh]
    for way in reversed(ways):
        text = re.sub(r'\btype(\s*)=\s*"MOCK"', r'type\1= "AWS_PROXY"', way.text)
        text = hcl.with_setting(text, "integration_http_method", '"POST"')
        code = _changed(code, way, hcl.with_setting(text, "uri", f"{function}.invoke_arn"))
    if ways:
        for method in reversed([it for it in _of(hcl.blocks(code), f"{REST[:-9]}_method") if it.address in fresh]):
            code = _changed(code, method, method.text.replace('"GET"', '"ANY"'))
    return hcl.splice(code, "\n\n".join(parts)) if parts else code


def _lets_in(principal: str, action: str, place: str, source: str) -> str:
    return (
        f'{{\n      Effect = "Allow"\n      Principal = {{ Service = "{principal}" }}\n      Action = "{action}"\n'
        f'      Resource = {place}\n      Condition = {{ StringEquals = {{ "aws:SourceArn" = {source}.arn }} }}\n    }}'
    )


def _with_its_key(code: str, bucket: hcl.Block, site: hcl.Block) -> str:
    blocks = hcl.blocks(code)
    ways = [
        it for it in _of(blocks, f"{BUCKET}_server_side_encryption_configuration") if hcl.mentions(it, bucket.address)
    ]
    keys = [it for it in _of(blocks, "aws_kms_key") if ways and hcl.mentions(ways[0], it.address)]
    if not ways or '"aws:kms"' not in ways[0].text or (keys and "policy" in hcl.settings(keys[0].text)):
        return code
    label = keys[0].labels[1] if keys else f"{bucket.labels[1]}_files"
    owner = (
        '{\n      Effect = "Allow"\n      Principal = { AWS = '
        '"arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }\n'
        '      Action = "kms:*"\n      Resource = "*"\n    }'
    )
    reader = _lets_in("cloudfront.amazonaws.com", "kms:Decrypt", '"*"', site.address)
    policy = f'jsonencode({{\n    Version = "2012-10-17"\n    Statement = [{owner}, {reader}]\n  }})'
    if keys:
        code = _changed(code, keys[0], hcl.with_setting(keys[0].text, "policy", policy))
    else:
        text = re.sub(
            r'(sse_algorithm\s*=\s*"aws:kms")', rf"\1\n      kms_master_key_id = aws_kms_key.{label}.arn", ways[0].text
        )
        code = hcl.splice(
            _changed(code, ways[0], text),
            f'resource "aws_kms_key" "{label}" {{\n  description = "Encrypts the files of this site"\n'
            f"  enable_key_rotation = true\n\n  policy = {policy}\n}}",
        )
    known = 'data "aws_caller_identity" "current"'
    return code if known in code else hcl.splice(code, f"{known} {{}}")


def with_its_files(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    sites = [it for it in _of(blocks, SITE) if it.address in fresh and CONTROL in it.text]
    origin = (
        re.search(r'\bdomain_name\s*=\s*("[^"]*\bs3\b[^"]*"|aws_s3_bucket\.[\w-]+\.\w+)', sites[0].text)
        if sites
        else None
    )
    buckets = _of(blocks, BUCKET)
    if len(sites) != 1 or origin is None or not buckets:
        return code
    site = sites[0]
    linked = [it for it in buckets if hcl.mentions(site, it.address)]
    named = [it for it in buckets if re.search(r"site|static|content|web|video|media|asset", it.labels[1])]
    bucket = next(iter(linked or (buckets if len(buckets) == 1 else named)), None)
    if bucket is None:
        return code
    text = site.text.replace(origin[1], f"{bucket.address}.bucket_regional_domain_name")
    code = _changed(code, site, text)
    rules = [it for it in _of(hcl.blocks(code), f"{BUCKET}_policy") if hcl.mentions(it, bucket.address)]
    if len(rules) == 1 and "cloudfront.amazonaws.com" not in rules[0].text:
        place = f'"${{{bucket.address}.arn}}/*"'
        allowed = _lets_in("cloudfront.amazonaws.com", "s3:GetObject", place, site.address)
        text = re.sub(r"(\bStatement\s*=\s*\[)", lambda it: f"{it[1]}{allowed}, ", rules[0].text, count=1)
        code = _with_its_key(_changed(code, rules[0], text), bucket, site)
    return code


def with_node_rights(code: str, fresh: Collection[str]) -> str:
    blocks, parts = hcl.blocks(code), list[str]()
    for nodes in [it for it in _of(blocks, "aws_eks_node_group") if it.address in fresh]:
        role = _role_of(nodes)
        held = "".join(it.text for it in blocks if role and hcl.mentions(it, f"aws_iam_role.{role}"))
        parts += [
            f'resource "aws_iam_role_policy_attachment" "{role}_{name}" {{\n  role = aws_iam_role.{role}.name\n'
            f'  policy_arn = "arn:aws:iam::aws:policy/{policy}"\n}}'
            for name, policy in NODES_NEED.items()
            if role and policy not in held
        ]
    return hcl.splice(code, "\n\n".join(parts)) if parts else code


def with_flows(code: str, request: str, fresh: Collection[str]) -> str:
    code = with_node_rights(with_its_files(with_its_calls(code, fresh), fresh), fresh)
    code = with_its_service(with_a_trigger(code, request, fresh), fresh)
    code = with_its_copies(with_its_rollout(code, fresh), fresh)
    return with_its_loads(with_its_build(with_its_shield(code, request, fresh), fresh), request, fresh)
