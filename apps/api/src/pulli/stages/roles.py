import re
from collections.abc import Collection

from pulli import hcl, trust

INVENTED = r'(?m)^(?P<before>[ \t]*(?:\w+_)?role(?:_arn)?[ \t]*=[ \t]*)"(?P<arn>arn:aws:iam::\d*:role/[^"$]*)"'
USED = r"(?m)^[ \t]*(?:\w+_)?role(?:_arn)?[ \t]*=[ \t]*aws_iam_role\.(\w+)\."
BY_DEFAULT = 'Service = "ec2.amazonaws.com"'


def _role(name: str, service: str) -> str:
    return (
        f'resource "aws_iam_role" "{name}" {{\n'
        f'  name_prefix = "{name.replace("_", "-")[:30]}-"\n'
        "  assume_role_policy = jsonencode({\n"
        '    Version = "2012-10-17"\n'
        "    Statement = [{\n"
        '      Effect    = "Allow"\n'
        f'      Principal = {{ Service = "{service}" }}\n'
        '      Action    = "sts:AssumeRole"\n'
        "    }]\n  })\n}"
    )


def _trusting(block: hcl.Block) -> set[str]:
    return set(re.findall(trust.PRINCIPAL, block.text))


def with_roles(code: str, request: str, tested: Collection[str]) -> str:
    fresh = [block for block in hcl.blocks(code) if block.kind == "resource" and block.address not in tested]
    for block in [item for item in fresh if not item.labels[0].startswith("aws_iam_")]:
        arns = [found["arn"] for found in re.finditer(INVENTED, block.text) if found["arn"] not in request]
        if not arns:
            continue
        service = trust.of_kind(block.labels[0])
        roles = {item.labels[1]: item for item in hcl.blocks(code) if item.labels[:1] == ("aws_iam_role",)}
        name = next((label for label, role in roles.items() if service in _trusting(role)), block.labels[1])
        now = next(item for item in hcl.blocks(code) if item.address == block.address)
        text = re.sub(INVENTED, rf"\g<before>aws_iam_role.{name}.arn", now.text)
        code = code[: now.start] + text + code[now.end :]
        if name not in roles:
            code = hcl.splice(code, _role(name, service))
    return code


def with_trust(code: str) -> str:
    users: dict[str, set[str]] = {}
    for block in hcl.blocks(code):
        if block.kind == "resource" and (block.labels[0] == "aws_iam_instance_profile" or "iam" not in block.labels[0]):
            for name in re.findall(USED, block.text):
                users.setdefault(name, set()).add(trust.of_kind(block.labels[0]))
    for block in reversed(hcl.blocks(code)):
        needed = users.get(block.labels[1], set()) if block.labels[:1] == ("aws_iam_role",) else set[str]()
        if needed and BY_DEFAULT in block.text and "ec2.amazonaws.com" not in needed:
            named = ", ".join(f'"{name}"' for name in sorted(needed))
            text = block.text.replace(BY_DEFAULT, f"Service = {named if len(needed) == 1 else f'[{named}]'}")
            code = code[: block.start] + text + code[block.end :]
    return code
