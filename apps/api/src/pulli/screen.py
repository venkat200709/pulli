import re
from collections.abc import Iterator
from typing import Any

import hcl2
from lark.exceptions import LarkError

from pulli import hcl
from pulli.shapes import Frozen

ALLOWED_BLOCKS = {"resource", "data", "locals", "variable", "output", "terraform", "provider"}
ALLOWED_PREFIXES = ("aws_", "random_")
ALLOWED_PROVIDERS = {"aws", "random"}
MAX_BYTES = 200_000
SUPPRESSION = re.compile(r"(checkov|bridgecrew|cortex)\s*:\s*skip|(tfsec|trivy|kics)[\s:-]+ignore", re.IGNORECASE)
READS_FILES = re.compile(
    r"(?<![\w.])(file|filebase64|fileset|filemd5|filesha1|filesha256|filesha512|filebase64sha256|filebase64sha512"
    r"|templatefile)\s*\("
)
HIDES_RESOURCES = {
    "aws_cloudformation_stack",
    "aws_cloudformation_stack_set",
    "aws_cloudcontrolapi_resource",
    "aws_serverlessapplicationrepository_cloudformation_stack",
}
RUNS_CODE = {"aws_lambda_invocation"}
KEEPS_SECRETS = {"aws_iam_access_key", "aws_iam_user_login_profile", "aws_iam_service_specific_credential"}
CREDENTIAL = r"[\w-]*(?:password|passwd|secret|secret_key|secret_string|access_key|api_key|private_key|token)"
SECRETS = (
    ("an AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an access token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{60,}|xox[abprs]-[\w-]{10,})")),
    (
        "a password or token",
        re.compile(
            rf"^[ \t]*\"?{CREDENTIAL}\"?[ \t]*[=:][ \t]*\"(?!\$\{{|true\"|false\")[^\"\n]{{4,}}\"",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
)
SECRET_DEFAULT = re.compile(r"^[ \t]*default[ \t]*=[ \t]*\"[^\"\n]{4,}\"", re.MULTILINE)


class Refusal(Frozen):
    rule: str
    message: str
    line: int
    block: str | None = None


def _line(text: str, at: int) -> int:
    return text.count("\n", 0, at) + 1


def _in_text(code: str) -> Iterator[Refusal]:
    for found in SUPPRESSION.finditer(code):
        yield Refusal(
            rule="suppression", message="A comment tells a checker to skip a check.", line=_line(code, found.start())
        )
    for name, pattern in SECRETS:
        for found in pattern.finditer(code):
            line = _line(code, found.start()) + found[0][: len(found[0]) - len(found[0].lstrip())].count("\n")
            yield Refusal(rule="secret", message=f"The code contains {name}.", line=line)


def _type_refused(kind: str) -> tuple[str, str] | None:
    if not kind.startswith(ALLOWED_PREFIXES):
        return "provider", f"{kind} needs a provider that is not on the allowed list."
    if kind in HIDES_RESOURCES:
        return "hidden_resources", f"{kind} creates resources that cannot be checked here."
    if kind in RUNS_CODE:
        return "runs_code", f"{kind} runs a program while Terraform plans or applies."
    if kind in KEEPS_SECRETS:
        return "secret", f"{kind} leaves a long-lived secret in the Terraform state."
    return None


def _in_block(block: hcl.Block) -> Iterator[Refusal]:
    def refuse(rule: str, message: str, line: int | None = None) -> Refusal:
        return Refusal(rule=rule, message=message, line=line or block.line, block=block.address)

    kind = block.labels[0] if block.labels else ""
    if block.kind == "module":
        yield refuse("module", "Modules are not allowed, because their code cannot be checked here.")
    elif block.kind not in ALLOWED_BLOCKS:
        yield refuse("block", f"Blocks of the kind {block.kind[:40]} are not allowed.")
    elif block.kind == "provider" and kind not in ALLOWED_PROVIDERS:
        yield refuse("provider", f"The provider {kind} is not on the allowed list.")
    elif block.kind == "data" and kind in {"external", "http"}:
        yield refuse("data_source", f"The {kind} data source can run programs or reach the internet.")
    elif block.kind in {"resource", "data"} and (refused := _type_refused(kind)):
        yield refuse(*refused)
    if block.kind == "variable" and re.search(CREDENTIAL, kind, re.IGNORECASE):
        for found in SECRET_DEFAULT.finditer(block.text):
            line = block.line + block.text.count("\n", 0, found.start())
            yield refuse("secret", f"The variable {kind[:40]} carries its secret in the code.", line)
    for found in READS_FILES.finditer(hcl.without_comments(block.text)):
        yield refuse("reads_files", f"{found[1]}() reads files from the machine that applies the code.")
    if line := hcl.line_of(block, "provisioner") or _nested(block, "provisioner"):
        yield refuse("provisioner", "Provisioners run commands on the machine that applies the code.", line)
    if block.kind == "terraform":
        if line := _nested(block, "backend") or _nested(block, "cloud"):
            yield refuse("backend", "The code picks its own state backend.", line)
        for source in re.finditer(r"source\s*=\s*\"([^\"]*)\"", block.text):
            if source[1] not in {"hashicorp/aws", "hashicorp/random"}:
                line = block.line + block.text.count("\n", 0, source.start())
                yield refuse("provider", f"The provider {source[1][:80]} is not on the allowed list.", line)


def _nested(block: hcl.Block, name: str) -> int | None:
    found = re.search(
        rf"^[ \t]*(?:dynamic[ \t]+)?\"?{name}\"?(?:[ \t]+\"?[\w-]*\"?)?[ \t]*\{{", block.text, re.MULTILINE
    )
    return block.line + block.text.count("\n", 0, found.start()) if found else None


def _hidden_blocks(code: str) -> list[str]:
    try:
        tree: dict[str, Any] = hcl2.loads(code)
    except LarkError:
        return []
    seen: set[tuple[str, ...]] = {(block.kind, *block.labels[:1]) for block in hcl.blocks(code)}
    parsed: set[tuple[str, ...]] = set()
    for kind, items in tree.items():
        if kind.startswith("__"):
            continue
        for item in items if isinstance(items, list) else []:
            labels = (
                [label.strip('"') for label in item if not label.startswith("__")] if isinstance(item, dict) else []
            )
            labelled = kind in {"resource", "data", "ephemeral", "module", "provider"}
            parsed.add((kind, labels[0]) if labelled and labels else (kind,))
    seen |= {(block.kind,) for block in hcl.blocks(code)}
    return sorted(" ".join(name) for name in parsed - seen)


def _found(code: str) -> list[Refusal]:
    refusals = [*_in_text(code), *(item for block in hcl.blocks(code) for item in _in_block(block))]
    return refusals + [
        Refusal(rule="unreadable", message=f"The block {name[:80]} is written in a way that hides it.", line=1)
        for name in _hidden_blocks(code)
    ]


def screen(code: str) -> tuple[Refusal, ...]:
    if len(code.encode()) > MAX_BYTES:
        return (Refusal(rule="size", message=f"The code is larger than {MAX_BYTES // 1000} KB.", line=1),)
    try:
        return tuple(sorted(_found(code), key=lambda item: item.line))
    except RecursionError:
        return (Refusal(rule="unreadable", message="The code is nested too deeply to read.", line=1),)
