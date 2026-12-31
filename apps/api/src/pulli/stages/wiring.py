import re
from collections.abc import Collection, Iterator

from pulli import hcl
from pulli.stages.inside import EGRESS, GROUP, INGRESS, way_out

BALANCERS, SERVER = {"aws_alb", "aws_lb"}, "aws_instance"
TARGETS, LISTENER, TIE = "aws_lb_target_group", "aws_lb_listener", "aws_lb_target_group_attachment"
SPEAKS_FIRST = {
    "aws_autoscaling_group",
    "aws_batch_compute_environment",
    "aws_db_proxy",
    "aws_dms_replication_instance",
    "aws_ecs_service",
    "aws_elb",
    "aws_emr_cluster",
    "aws_launch_template",
    "aws_sagemaker_notebook_instance",
    *BALANCERS,
}
MANY = r"\b(?:servers|instances|machines|both|all)\b"
BALANCER = r"\bload[ -]?balanc\w*|\b(?:alb|nlb|elb)\b"
TIMES = (
    r"\b(?:nightly|hourly|daily|weekly|on (?:a|the) schedule|"
    r"(?:every|each) (?:\d+ |few |other )?(?:minutes?|hours?|nights?|mornings?|evenings?|days?|weeks?))\b"
)
OFTEN = r"\b(?:every|each) (?:(\d+) )?(minute|hour|day)s?\b"
CLOCK = r"\bat (\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b"
PART_OF_DAY = {"morning": 6, "evening": 19}
ALARM, TOPIC = "aws_cloudwatch_metric_alarm", "aws_sns_topic"
AWS_KEY = r'kms_master_key_id\s*=\s*"alias/aws/sns"'
SCHEDULE, QUEUE = "aws_scheduler_schedule", "aws_batch_job_queue"
SCHEDULES = {
    SCHEDULE,
    "aws_autoscaling_schedule",
    "aws_backup_plan",
    "aws_cloudwatch_event_rule",
    "aws_config_config_rule",
    "aws_dlm_lifecycle_policy",
    "aws_glue_crawler",
    "aws_glue_trigger",
    "aws_redshift_snapshot_schedule",
    "aws_s3_bucket_inventory",
    "aws_ssm_maintenance_window",
}
CALLS = "arn:aws:scheduler:::aws-sdk:"
RUNS: dict[str, tuple[str, str, str]] = {
    "aws_lambda_function": ("lambda:InvokeFunction", "", ""),
    "aws_sfn_state_machine": ("states:StartExecution", "", ""),
    "aws_batch_job_definition": ("batch:SubmitJob", "batch:submitJob", "JobDefinition = {}.arn"),
    "aws_codebuild_project": ("codebuild:StartBuild", "codebuild:startBuild", "ProjectName = {}.name"),
    "aws_glue_job": ("glue:StartJobRun", "glue:startJobRun", "JobName = {}.name"),
}


def _groups(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(rf"\b({GROUP}\.[\w-]+)\.id\b", text)))


def _users(blocks: list[hcl.Block], address: str) -> list[hcl.Block]:
    return [it for it in blocks if it.kind == "resource" and it.address != address and hcl.mentions(it, address)]


def _network(blocks: list[hcl.Block], group: str) -> str | None:
    text = next((block.text for block in blocks if block.address == group), "")
    found = re.search(r"\baws_vpc\.([\w-]+)", text)
    return found[1] if found else None


def _goes(blocks: list[hcl.Block], group: str, way: str) -> bool:
    own = next((block.text for block in blocks if block.address == group), "")
    rules = [it for it in _users(blocks, group) if "_rule" in it.labels[0]]
    mine = [it for it in rules if re.search(rf"\bsecurity_group_id\s*=\s*{re.escape(group)}\.", it.text)]
    inline = re.search(rf"(?m)^\s*{way}\s*[{{=]", own) is not None
    return inline or any(way in it.labels[0] or f'"{way}"' in it.text for it in mine)


def with_a_way_out(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    for block in blocks:
        if block.labels[:1] != (GROUP,) or block.address not in fresh or _goes(blocks, block.address, "egress"):
            continue
        home = _network(blocks, block.address)
        speaks = any(it.labels[0] in SPEAKS_FIRST for it in _users(blocks, block.address))
        if home and speaks and f"{EGRESS}.{block.labels[1]}" not in {it.address for it in blocks}:
            code = hcl.splice(code, way_out(block.labels[1], home, request))
    return code


def _rule(group: str, label: str, why: str, port: str, source: str) -> str:
    return (
        f'resource "{INGRESS}" "{label}" {{\n  security_group_id = {group}.id\n  description = "{why}"\n'
        f'  ip_protocol = "tcp"\n  from_port = {port}\n  to_port = {port}\n  {source}\n}}'
    )


def _tied_servers(blocks: list[hcl.Block], request: str, target: hcl.Block) -> Iterator[str]:
    servers = [block for block in blocks if block.labels[:1] == (SERVER,)]
    together = any(
        re.search(BALANCER, part, re.IGNORECASE) and re.search(MANY, part, re.IGNORECASE)
        for part in re.split(r"[.;\n]", request)
    )
    if len(servers) == 1 or together:
        for server in servers:
            label = target.labels[1] if len(servers) == 1 else f"{target.labels[1]}_{server.labels[1]}"
            yield (
                f'resource "{TIE}" "{label}" {{\n  target_group_arn = {target.address}.arn\n'
                f"  target_id        = {server.address}.id\n}}"
            )


def with_its_targets(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    for target in [it for it in blocks if it.labels[:1] == (TARGETS,) and it.address in fresh]:
        if any(it.labels[0] not in {LISTENER, "aws_lb_listener_rule"} for it in _users(blocks, target.address)):
            continue
        if '"lambda"' in target.text or '"ip"' in target.text:
            continue
        code = hcl.splice(code, "\n\n".join(_tied_servers(blocks, request, target)))
    return code


def _behind(blocks: list[hcl.Block], balancer: hcl.Block) -> Iterator[tuple[str, str]]:
    listeners = [it for it in _users(blocks, balancer.address) if it.labels[0] == LISTENER]
    for target in [it for it in blocks if it.labels[:1] == (TARGETS,)]:
        port = re.search(r"(?m)^\s*port\s*=\s*(\d+)", target.text)
        if port is None or not any(hcl.mentions(it, target.address) for it in listeners):
            continue
        for user in _users(blocks, target.address):
            served = [it for it in blocks if it.labels[:1] == (SERVER,) and hcl.mentions(user, it.address)]
            inner = re.search(r"\bcontainer_port\s*=\s*(\d+)", user.text)
            for item in [*served, *([user] if user.labels[0] == "aws_ecs_service" else [])]:
                yield from ((group, inner[1] if inner else port[1]) for group in _groups(item.text))


def with_doors(code: str, fresh: Collection[str]) -> str:
    blocks, found = hcl.blocks(code), dict[str, str]()
    have = {block.address for block in blocks}
    for balancer in [it for it in blocks if it.labels[:1] and it.labels[0] in BALANCERS and it.address in fresh]:
        group = next(iter(_groups(balancer.text)), None)
        home = _network(blocks, group) if group else None
        if group is None or home is None or group not in fresh:
            continue
        label = group.split(".")[1]
        shut = re.search(r"\binternal\s*=\s*true\b", balancer.text)
        for listener in [it for it in _users(blocks, balancer.address) if it.labels[0] == LISTENER]:
            port = re.search(r"(?m)^\s*port\s*=\s*\"?(\d+)", listener.text)
            if port and (shut or port[1] == "443") and not _goes(blocks, group, "ingress"):
                source = f"cidr_ipv4 = aws_vpc.{home}.cidr_block" if shut else 'cidr_ipv4 = "0.0.0.0/0"'
                why = "Everything inside the network" if shut else "HTTPS from the internet"
                found[f"{label}_from_{port[1]}"] = _rule(group, f"{label}_from_{port[1]}", why, port[1], source)
        for inner, port in _behind(blocks, balancer):
            name = f"{inner.split('.')[1]}_from_{label}"
            linked = any(hcl.mentions(it, inner) and hcl.mentions(it, group) for it in blocks)
            if inner != group and not linked:
                source = f"referenced_security_group_id = {group}.id"
                found[name] = _rule(inner, name, "From the load balancer", port, source)
    more = [text for name, text in found.items() if f"{INGRESS}.{name}" not in have]
    return hcl.splice(code, "\n\n".join(more)) if more else code


def _with_its_topic(code: str, topic: hcl.Block) -> str:
    label = f"{topic.labels[1]}_key"
    if f'"aws_kms_key" "{label}"' in code or not re.search(AWS_KEY, topic.text):
        return code
    text = re.sub(AWS_KEY, f"kms_master_key_id = aws_kms_key.{label}.id", topic.text)
    return hcl.splice(
        code[: topic.start] + text + code[topic.end :],
        f"""data "aws_caller_identity" "current" {{}}

resource "aws_kms_key" "{label}" {{
  description         = "Encrypts the messages of this topic"
  enable_key_rotation = true

  policy = jsonencode({{
    Version = "2012-10-17"
    Statement = [
      {{
        Effect    = "Allow"
        Principal = {{ AWS = "arn:aws:iam::${{data.aws_caller_identity.current.account_id}}:root" }}
        Action    = "kms:*"
        Resource  = "*"
      }},
      {{
        Effect    = "Allow"
        Principal = {{ Service = "cloudwatch.amazonaws.com" }}
        Action    = ["kms:Decrypt", "kms:GenerateDataKey*"]
        Resource  = "*"
      }},
    ]
  }})
}}""",
    )


def with_alarms(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    alarms = [it for it in blocks if it.labels[:1] == (ALARM,) and it.address in fresh]
    topics = [it for it in blocks if it.labels[:1] == (TOPIC,)]
    servers = [it.address for it in blocks if it.labels[:1] == (SERVER,)]
    for alarm in reversed(alarms):
        text, known = alarm.text, hcl.settings(alarm.text)
        if "dimensions" not in known and len(servers) == 1 and '"AWS/EC2"' in text:
            text = hcl.with_setting(text, "dimensions", f"{{ InstanceId = {servers[0]}.id }}")
        if "alarm_actions" not in known and len(topics) == 1:
            text = hcl.with_setting(text, "alarm_actions", f"[{topics[0].address}.arn]")
        code = code[: alarm.start] + text + code[alarm.end :]
    if alarms and len(topics) == 1 and topics[0].address in fresh:
        now = next(it for it in hcl.blocks(code) if it.address == topics[0].address)
        used = any(hcl.mentions(it, now.address) for it in hcl.blocks(code) if it.labels[:1] == (ALARM,))
        code = _with_its_topic(code, now) if used else code
    return code


def when(request: str) -> str:
    clock, often = re.search(CLOCK, request, re.IGNORECASE), re.search(OFTEN, request, re.IGNORECASE)
    hour, minute = next((at for word, at in PART_OF_DAY.items() if word in request.lower()), 2), 0
    if clock:
        half = (clock[3] or "").lower()
        hour = int(clock[1]) % 12 + (12 if half == "pm" else 0) if half else int(clock[1])
        minute = int(clock[2] or 0)
    if hour > 23 or minute > 59:
        hour, minute = 2, 0
    if often and not (often[2].lower() == "day" and (often[1] is None or clock)):
        number, unit = int(often[1] or 1) or 1, often[2].lower()
        return f"rate({number} {unit}{'' if number == 1 else 's'})"
    if re.search(r"\bhourly\b", request, re.IGNORECASE):
        return "rate(1 hour)"
    if re.search(r"\bweek(?:ly|s)?\b", request, re.IGNORECASE):
        return f"cron({minute} {hour} ? * MON *)"
    return f"cron({minute} {hour} * * ? *)"


def needs_a_schedule(request: str, kinds: Collection[str]) -> str | None:
    said = re.search(TIMES, request, re.IGNORECASE)
    runs = [kind for kind in RUNS if kind in kinds]
    return said[0] if said and len(runs) == 1 and not SCHEDULES & set(kinds) else None


def with_a_schedule(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    runs = [block for block in blocks if block.kind == "resource" and block.labels[0] in RUNS]
    schedules = [block for block in blocks if block.labels[:1] == (SCHEDULE,) and block.address in fresh]
    said = re.search(TIMES, request, re.IGNORECASE)
    if not said or len(runs) != 1 or len(schedules) != 1 or hcl.mentions(schedules[0], runs[0].address):
        return code
    thing, schedule = runs[0], schedules[0]
    action, call, given = RUNS[thing.labels[0]]
    queue = next((block.address for block in blocks if block.labels[:1] == (QUEUE,)), None)
    if thing.labels[0] == "aws_batch_job_definition" and queue is None:
        return code
    label = schedule.labels[1]
    old = {f"aws_iam_role.{label}", f"aws_iam_role_policy.{label}", f"aws_sqs_queue.{label}"} & set(fresh)
    others = [block for block in blocks if block.address not in old | {schedule.address}]
    if any(hcl.mentions(block, address) for block in others for address in old):
        return code
    values = [given.format(thing.address)] if given else []
    if queue and call.startswith("batch"):
        values = [f"JobName = {hcl.quoted(label.replace('_', '-'))}", *values, f"JobQueue = {queue}.arn"]
    listed = "\n".join(f"      {value}" for value in values)
    handed = f"\n    input = jsonencode({{\n{listed}\n    }})" if values else ""
    target = f'"{CALLS}{call}"' if call else f"{thing.address}.arn"
    places = [f"{thing.address}.arn", *([f"{queue}.arn"] if queue and call.startswith("batch") else [])]
    prefix = f"{label.replace('_', '-')[:30]}-"
    text = f"""resource "aws_iam_role" "{label}" {{
  name_prefix = "{prefix}"
  assume_role_policy = jsonencode({{
    Version = "2012-10-17"
    Statement = [{{
      Effect    = "Allow"
      Principal = {{ Service = "scheduler.amazonaws.com" }}
      Action    = "sts:AssumeRole"
    }}]
  }})
}}

resource "aws_iam_role_policy" "{label}" {{
  name_prefix = "{prefix}"
  role        = aws_iam_role.{label}.id
  policy = jsonencode({{
    Version = "2012-10-17"
    Statement = [{{
      Effect   = "Allow"
      Action   = "{action}"
      Resource = [{", ".join(places)}]
    }}]
  }})
}}

resource "{SCHEDULE}" "{label}" {{
  name                = "{label.replace("_", "-")}"
  schedule_expression = "{when(request)}"

  flexible_time_window {{
    mode = "OFF"
  }}

  target {{
    arn      = {target}
    role_arn = aws_iam_role.{label}.arn{handed}
  }}
}}"""
    return hcl.splice(hcl.without(code, [block for block in blocks if block.address in old | {schedule.address}]), text)
