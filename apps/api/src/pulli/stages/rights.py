import re
from collections.abc import Iterable

from pulli import hcl
from pulli.stages.naming import SENTENCE

FUNCTION, KEY = "aws_lambda_function", "aws_kms_key"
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
CALLED = {
    "aws_s3_bucket": r"\b(?:buckets?|s3|files?|objects?)\b",
    "aws_dynamodb_table": r"\b(?:tables?|dynamodb)\b",
    "aws_sqs_queue": r"\b(?:queues?|sqs)\b",
    "aws_sns_topic": r"\b(?:topics?|sns)\b",
    "aws_secretsmanager_secret": r"\b(?:secrets?|passwords?)\b",
}
A_FUNCTION, GOES_ON = r"\b(?:lambdas?|functions?)\b", r"\s*(?:and |then )?(?:it|this|they)\b"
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


def _keys_of(blocks: list[hcl.Block], address: str) -> list[str]:
    near = [block for block in blocks if block.address == address or hcl.mentions(block, address)]
    keys = [block.address for block in blocks if block.labels[:1] == (KEY,)]
    return [key for key in keys if any(hcl.mentions(block, key) for block in near)]


def _granted(blocks: list[hcl.Block], role: str, address: str) -> bool:
    return any(
        block.labels[:1] == ("aws_iam_role_policy",) and hcl.mentions(block, role) and hcl.mentions(block, address)
        for block in blocks
    )


def with_rights(code: str, request: str, added: Iterable[str]) -> str:
    blocks, fresh = hcl.blocks(code), set(added)
    have = {block.address for block in blocks}
    reads = re.search(READS, request, re.IGNORECASE) is not None
    writes = re.search(WRITES, request, re.IGNORECASE) is not None
    meant, found = _meant(request), list[str]()
    not_for_it = " ".join(block.text for block in blocks if block.labels[:1] and block.labels[0] in KEEP_RECORDS)
    for function in blocks:
        role = re.search(r"\baws_iam_role\.([\w-]+)\.arn", function.text)
        if function.labels[:1] != (FUNCTION,) or function.address not in fresh or role is None:
            continue
        home, statements = f"aws_iam_role.{role[1]}", list[str]()
        for block in blocks:
            if block.kind != "resource" or block.labels[0] not in meant or _granted(blocks, home, block.address):
                continue
            if re.search(rf"\b(?:target_bucket|s3_bucket_name)\s*=\s*{re.escape(block.address)}\.", not_for_it):
                continue
            to_read, to_write, below = MAY[block.labels[0]]
            actions = (*(to_read if reads or not writes else ()), *(to_write if writes else ()))
            if actions:
                place = f'"${{{block.address}.arn}}{below}"' if below else f"{block.address}.arn"
                statements.append(_statement(sorted(actions), place))
                keys = _keys_of(blocks, block.address)
                statements += [_statement(("kms:Decrypt", "kms:GenerateDataKey"), f"{key}.arn") for key in keys]
        name = f"{role[1]}_may"
        if statements and home in have and f"aws_iam_role_policy.{name}" not in have:
            listed = "\n".join(dict.fromkeys(statements))
            found.append(
                f'resource "aws_iam_role_policy" "{name}" {{\n  role = {home}.id\n  policy = jsonencode({{\n'
                f'    Version = "2012-10-17"\n    Statement = [\n{listed}\n    ]\n  }})\n}}'
            )
    return hcl.splice(code, "\n\n".join(found)) if found else code
