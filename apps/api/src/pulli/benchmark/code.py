import re

from pulli import hcl
from pulli.stages.validate import tidy

FENCE = re.compile(r"^```([\w-]*)[^\n]*\n(.*?)(?:^```|\Z)", re.DOTALL | re.MULTILINE)
TERRAFORM = {"", "hcl", "terraform", "tf"}
STAND_INS = (
    (r"cidr", '"10.0.0.0/16"'),
    (r"password|secret", '"Stand-in-4-an-input"'),
    (r"region", '"us-east-1"'),
    (r"account", '"000000000000"'),
    (r"arn", '"arn:aws:iam::000000000000:role/stand-in"'),
)
BY_TYPE = (("number", "1"), ("bool", "true"), ("list", "[]"), ("set", "[]"), ("map", "{}"), ("object", "{}"))


def terraform_in(answer: str) -> str:
    found = [text for label, text in FENCE.findall(answer) if label.lower() in TERRAFORM and hcl.blocks(text)]
    code = "\n".join(found) if found else re.sub(r"^```.*$", "", answer, flags=re.MULTILINE)
    return code.strip() + "\n" if hcl.blocks(code) else ""


def _stand_in(block: hcl.Block) -> str:
    kind = re.search(r"^\s*type\s*=\s*(\w+)", block.text, re.MULTILINE)
    for name, value in BY_TYPE:
        if kind and kind[1] == name:
            return value
    name = block.labels[0] if block.labels else ""
    return next((value for pattern, value in STAND_INS if re.search(pattern, name, re.IGNORECASE)), '"stand-in"')


def inputs_without_value(code: str) -> tuple[str, ...]:
    return tuple(
        block.labels[0]
        for block in hcl.blocks(code)
        if block.kind == "variable" and block.labels and "default" not in hcl.settings(block.text)
    )


def ready_to_plan(answer: str) -> str:
    code = hcl.without_comments(tidy(terraform_in(answer)))
    for block in reversed(hcl.blocks(code)):
        if block.kind == "variable" and "default" not in hcl.settings(block.text):
            code = code[: block.start] + hcl.with_setting(block.text, "default", _stand_in(block)) + code[block.end :]
    return code.strip() + "\n" if code.strip() else ""


def region_of(answer: str) -> str | None:
    found = re.search(r'provider\s+"aws"\s*\{[^}]*?region\s*=\s*"([a-z0-9-]+)"', answer)
    return found[1] if found else None
