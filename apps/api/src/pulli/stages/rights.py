import re
from collections.abc import Collection, Iterable, Iterator

from pulli import hcl
from pulli.stages.keeping import items
from pulli.stages.naming import SENTENCE

FUNCTION, BUILD, BUCKET, KEY = "aws_lambda_function", "aws_codebuild_project", "aws_s3_bucket", "aws_kms_key"
KEEP_RECORDS = {"aws_cloudtrail", "aws_s3_bucket_logging"}
READS = (
    r"\b(?:read|load|fetch|download|process|resiz|convert|scan|analy[sz]|consum|handl|receiv|poll|triggered|when)\w*"
)
WRITES = (
    r"\b(?:writ|stor|sav|upload|put|insert|updat|record|resiz|convert|thumbnail|send|publish|push|keep)\w*|"
    r"\bcreat\w* (?:items|records)\b"
)
MAY: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "aws_s3_bucket": (("s3:GetObject",), ("s3:PutObject",), "/*"),
    "aws_dynamodb_table": (("dynamodb:GetItem", "dynamodb:Query"), ("dynamodb:PutItem", "dynamodb:UpdateItem"), ""),
    "aws_sqs_queue": (
        ("sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ReceiveMessage"),
        ("sqs:SendMessage",),
        "",
    ),
    "aws_sns_topic": ((), ("sns:Publish",), ""),
    "aws_secretsmanager_secret": (("secretsmanager:GetSecretValue",), (), ""),
}
FED = "aws_lambda_event_source_mapping"
FEEDS = {
    "aws_dynamodb_table": (
        "dynamodb:DescribeStream",
        "dynamodb:GetRecords",
        "dynamodb:GetShardIterator",
        "dynamodb:ListStreams",
    ),
    "aws_kinesis_stream": (
        "kinesis:DescribeStream",
        "kinesis:DescribeStreamSummary",
        "kinesis:GetRecords",
        "kinesis:GetShardIterator",
        "kinesis:ListShards",
    ),
    "aws_sqs_queue": MAY["aws_sqs_queue"][0],
}
CALLED = {
    "aws_s3_bucket": r"\b(?:buckets?|s3|files?|objects?)\b",
    "aws_dynamodb_table": r"\b(?:tables?|dynamodb)\b",
    "aws_sqs_queue": r"\b(?:queues?|sqs)\b",
    "aws_sns_topic": r"\b(?:topics?|sns)\b",
    "aws_secretsmanager_secret": r"\b(?:secrets?|passwords?)\b",
}
A_FUNCTION, GOES_ON = r"\b(?:lambdas?|functions?)\b", r"\s*(?:and |then )?(?:it|this|they)\b"
KEPT_IN_IT = r"\b(?:artifacts?|results?|outputs?|logs?|stor(?:e|es|ed|ing)|sav(?:e|es|ed|ing))\b"
SOURCE = "source.zip"
NOTHING_KEPT = r'\btype\s*=\s*"NO_ARTIFACTS"'
SETS_IT_OFF = r"\b(?:trigger|invok|notif|event|when|start|call|between)\w*"


def _meant(request: str) -> set[str]:
    found, about = set[str](), False
    for sentence in re.split(SENTENCE, request):
        named = re.search(A_FUNCTION, sentence, re.IGNORECASE)
        about = bool(named or (about and re.match(GOES_ON, sentence, re.IGNORECASE)))
        after = sentence[named.end() :] if named and not re.search(SETS_IT_OFF, sentence, re.IGNORECASE) else sentence
        found |= {kind for kind, words in CALLED.items() if about and re.search(words, after, re.IGNORECASE)}
    return found or set(CALLED)


def _statement(actions: Iterable[str], place: str) -> str:
    listed = ", ".join(f'"{name}"' for name in actions)
    return f"""      {{
        Effect   = "Allow"
        Action   = [{listed}]
        Resource = {place}
      }},"""


def keys_of(blocks: list[hcl.Block], address: str) -> list[str]:
    near = [block for block in blocks if block.address == address or hcl.mentions(block, address)]
    keys = [block.address for block in blocks if block.labels[:1] == (KEY,)]
    return [key for key in keys if any(hcl.mentions(block, key) for block in near)]


def _for_records(blocks: list[hcl.Block], address: str) -> bool:
    kept = " ".join(block.text for block in blocks if block.labels[:1] and block.labels[0] in KEEP_RECORDS)
    return re.search(rf"\b(?:target_bucket|s3_bucket_name)\s*=\s*{re.escape(address)}\.", kept) is not None


def _granted(blocks: list[hcl.Block], role: str, address: str) -> bool:
    return any(
        block.labels[:1] == ("aws_iam_role_policy",) and hcl.mentions(block, role) and hcl.mentions(block, address)
        for block in blocks
    )


def _sources(blocks: list[hcl.Block], role: str, function: str) -> Iterator[tuple[str, tuple[str, ...], str]]:
    for tie in [it for it in blocks if it.labels[:1] == (FED,) and hcl.mentions(it, function)]:
        found = re.search(r"\bevent_source_arn\s*=\s*((aws_\w+)\.[\w-]+)\.(\w+)", tie.text)
        if found and found[2] in FEEDS and not _granted(blocks, role, found[1]):
            yield found[1], FEEDS[found[2]], f"{found[1]}.{found[3]}"


def with_rights(code: str, request: str, added: Iterable[str]) -> str:
    blocks, fresh = hcl.blocks(code), set(added)
    have = {block.address for block in blocks}
    reads = re.search(READS, request, re.IGNORECASE) is not None
    writes = re.search(WRITES, request, re.IGNORECASE) is not None
    meant, found = _meant(request), list[str]()
    for function in blocks:
        role = re.search(r"\baws_iam_role\.([\w-]+)\.arn", function.text)
        if function.labels[:1] != (FUNCTION,) or function.address not in fresh or role is None:
            continue
        home = f"aws_iam_role.{role[1]}"
        sources = list(_sources(blocks, home, function.address))
        statements = [_statement(actions, place) for _, actions, place in sources]
        fed = {address for address, _, _ in sources if not address.startswith("aws_dynamodb_table.")}
        for block in blocks:
            if block.kind != "resource" or block.labels[0] not in meant or _granted(blocks, home, block.address):
                continue
            if block.address in fed:
                continue
            if _for_records(blocks, block.address):
                continue
            to_read, to_write, below = MAY[block.labels[0]]
            actions = (*(to_read if reads or not writes else ()), *(to_write if writes else ()))
            if actions:
                place = f'"${{{block.address}.arn}}{below}"' if below else f"{block.address}.arn"
                statements.append(_statement(sorted(actions), place))
                keys = keys_of(blocks, block.address)
                statements += [_statement(("kms:Decrypt", "kms:GenerateDataKey"), f"{key}.arn") for key in keys]
        name = f"{role[1]}_may"
        if statements and home in have and f"aws_iam_role_policy.{name}" not in have:
            found.append(_policy(role[1], "may", statements))
    return hcl.splice(code, "\n\n".join(found)) if found else code


def with_job_rights(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    buckets = [block.address for block in blocks if block.labels[:1] == (BUCKET,)]
    for job in [it for it in blocks if it.labels[:1] in {("aws_glue_job",), ("aws_glue_crawler",)}]:
        role = re.search(r"\baws_iam_role\.([\w-]+)\.", job.text)
        used = [name for name in buckets if hcl.mentions(job, name)] or (buckets if len(buckets) == 1 else [])
        used = [name for name in used if role and not _granted(blocks, f"aws_iam_role.{role[1]}", name)]
        if role is None or job.address not in fresh or not used or f"aws_iam_role_policy.{role[1]}_files" in code:
            continue
        actions = ("s3:DeleteObject", "s3:GetObject", "s3:PutObject") if "job" in job.labels[0] else ("s3:GetObject",)
        listed = [_statement(("s3:ListBucket",), f"{name}.arn") for name in used]
        listed += [_statement(actions, f'"${{{name}.arn}}/*"') for name in used]
        keys = dict.fromkeys(f"{key}.arn" for name in used for key in keys_of(blocks, name))
        listed += [_statement(("kms:Decrypt", "kms:GenerateDataKey"), key) for key in keys]
        code = hcl.splice(code, _policy(role[1], "files", listed))
    return code


def _with_a_source(text: str, bucket: str) -> str:
    for item in reversed(items(text)):
        body = text[item.start : item.end]
        if item.name == "source" and re.search(r'\btype\s*=\s*"S3"', body):
            whole = rf"\blocation(\s*)=\s*{re.escape(bucket)}\.(?:bucket|id)\b"
            found = re.sub(whole, rf'location\1= "${{{bucket}.bucket}}/{SOURCE}"', body)
            text = text[: item.start] + found + text[item.end :]
        if item.name == "artifacts" and re.search(r'\btype\s*=\s*"S3"', body) and not re.search(r"\bname\s*=", body):
            text = text[: item.start] + body.replace("{", '{\n    name = "results"', 1) + text[item.end :]
    return text


def with_artifacts(code: str, request: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    buckets = [block.address for block in blocks if block.labels[:1] == (BUCKET,)]
    places = [address for address in buckets if not _for_records(blocks, address)]
    if len(places) != 1 or not re.search(KEPT_IN_IT, request, re.IGNORECASE):
        return code
    for block in reversed([it for it in blocks if it.labels[:1] == (BUILD,) and it.address in fresh]):
        role = re.search(r"\baws_iam_role\.([\w-]+)\.arn", block.text)
        there = hcl.mentions(block, places[0])
        if role is None or not (there or re.search(NOTHING_KEPT, block.text)):
            continue
        if there and _granted(blocks, f"aws_iam_role.{role[1]}", places[0]):
            continue
        kept = f'type     = "S3"\n    location = {places[0]}.bucket\n    name     = "{block.labels[1]}"'
        text = _with_a_source(re.sub(NOTHING_KEPT, kept, block.text), places[0])
        reads = ("s3:GetObject", "s3:GetObjectVersion") if SOURCE in text else ()
        keys = [f"{key}.arn" for key in keys_of(blocks, places[0])]
        allowed = [_statement((*reads, "s3:PutObject"), f'"${{{places[0]}.arn}}/*"')]
        allowed += [_statement(("kms:Decrypt", "kms:GenerateDataKey"), key) for key in keys]
        code = hcl.splice(code[: block.start] + text + code[block.end :], _policy(role[1], "keeps", allowed))
    return code


def _policy(role: str, does: str, statements: Iterable[str]) -> str:
    listed = "\n".join(dict.fromkeys(statements))
    return (
        f'resource "aws_iam_role_policy" "{role}_{does}" {{\n'
        f"  role = aws_iam_role.{role}.id\n  policy = jsonencode({{\n"
        f'    Version = "2012-10-17"\n    Statement = [\n{listed}\n    ]\n  }})\n}}'
    )
