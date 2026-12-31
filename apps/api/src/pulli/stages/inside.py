import re
from collections.abc import Collection, Iterable
from ipaddress import IPv4Network

from pulli import hcl
from pulli.library import Library
from pulli.ranges import network
from pulli.stages.keeping import items

FUNCTION, BUILD, CLUSTER = "aws_lambda_function", "aws_codebuild_project", "aws_msk_cluster"
ADDRESS, HOLDS_ADDRESS = "aws_eip", {"aws_eip_association", "aws_lb", "aws_nat_gateway", "aws_networkfirewall_firewall"}
SUBNET, GROUP = "aws_subnet", "aws_security_group"
INGRESS, EGRESS = "aws_vpc_security_group_ingress_rule", "aws_vpc_security_group_egress_rule"
NOT_OUTSIDE = r"\b(?:prevent|block|den|stop|no|not|never|without|isolat)\w*\b[^.;\n]{0,60}\binternet\b"
CALLED = {FUNCTION: r"(?:lambdas?|functions?)", BUILD: r"(?:code ?builds?|build projects?|builds?)"}
IN_IT = r"\b(?:in|inside|within|into|through|joined to|connected to|attached to|access to)\b"
A_NETWORK = r"\b(?:vpcs?|networks?|(?:private )?subnets?)\b"
A_STORE = r"\b(?:databases?|postgres\w*|mysql|mariadb|rds|aurora|redis|valkey|memcached|elasticache|cache)\b"
USES = r"\b(?:read|writ|connect|quer|access|reach|talk|us(?:e|es|ing)\b|load|sav|stor)\w*"
IN_PRIVATE = {
    "aws_db_instance",
    "aws_elasticache_cluster",
    "aws_elasticache_replication_group",
    "aws_rds_cluster",
}
LIVES_THERE = {
    "aws_autoscaling_group",
    "aws_ecs_service",
    "aws_eks_cluster",
    "aws_instance",
    "aws_lb",
    "aws_msk_cluster",
}
PORTS = {"postgres": 5432, "mysql": 3306, "mariadb": 3306, "redis": 6379, "valkey": 6379, "memcached": 11211}
VPC_RIGHTS = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
OWN_RIGHTS = {"aws_iam_role_policy", "aws_iam_role_policy_attachment"}
VERSIONS = "aws_s3_bucket_versioning"
NOTHING_WITHOUT = {
    "aws_cognito_user_pool": "aws_cognito_user_pool_client",
    "aws_docdb_cluster": "aws_docdb_cluster_instance",
    "aws_neptune_cluster": "aws_neptune_cluster_instance",
    "aws_rds_cluster": "aws_rds_cluster_instance",
}
TIES = ("_attachment", "_association")
STRUCTURE = r"[^.;\n]{0,80}?"


def _said(kind: str, request: str, alone: bool) -> bool:
    here, listed = CALLED[kind], alone and re.search(r"\bsecurity groups?\b", request, re.IGNORECASE)
    inside = re.search(rf"\b{here}\b{STRUCTURE}{IN_IT}[^.;\n]{{0,40}}{A_NETWORK}", request, re.IGNORECASE)
    around = re.search(rf"{A_NETWORK}{STRUCTURE}\bfor (?:the |a |an )?\w*\s?{here}\b", request, re.IGNORECASE)
    return bool(inside or around or (listed and re.search(A_NETWORK, request, re.IGNORECASE)))


def goes_inside(request: str, kinds: Iterable[str]) -> set[str]:
    have = set(kinds)
    uses = re.search(rf"\b{CALLED[FUNCTION]}\b{STRUCTURE}{USES}[^.;\n]{{0,60}}?{A_STORE}", request, re.IGNORECASE)
    alone = not have & (IN_PRIVATE | LIVES_THERE)
    found = {kind for kind in CALLED if kind in have and _said(kind, request, alone)}
    return found | ({FUNCTION} if FUNCTION in have and uses and have & IN_PRIVATE else set())


def _network_of(blocks: list[hcl.Block]) -> tuple[str, list[str]] | None:
    home = next((block.labels[1] for block in blocks if block.labels[:1] == ("aws_vpc",)), None)
    subnets = [block for block in blocks if block.labels[:1] == (SUBNET,) and hcl.mentions(block, f"aws_vpc.{home}")]
    private = [block.address for block in subnets if "private" in block.labels[1]]
    return (home, private or [block.address for block in subnets]) if home and subnets else None


def way_out(label: str, home: str, request: str) -> str:
    shut = re.search(NOT_OUTSIDE, request, re.IGNORECASE)
    where = f"aws_vpc.{home}.cidr_block" if shut else '"0.0.0.0/0"'
    return (
        f'resource "{EGRESS}" "{label}" {{\n  security_group_id = {GROUP}.{label}.id\n'
        f'  description       = "{"Everything inside the network" if shut else "Every outgoing connection"}"\n'
        f'  ip_protocol       = "-1"\n  cidr_ipv4         = {where}\n}}'
    )


def _group_for(blocks: list[hcl.Block], fresh: Collection[str], label: str, home: str, request: str) -> tuple[str, str]:
    for block in blocks:
        users = [it for it in blocks if hcl.mentions(it, block.address)]
        if block.labels[:1] == (GROUP,) and block.address in fresh and all("_rule" in it.labels[0] for it in users):
            out = "egress" in block.text or any("egress" in f"{it.labels[0]} {it.text}" for it in users)
            return block.address, "" if out else way_out(block.labels[1], home, request)
    return f"{GROUP}.{label}", (
        f'resource "{GROUP}" "{label}" {{\n  name_prefix = "{label.replace("_", "-")[:30]}-"\n'
        f'  description = "Traffic of {label.replace("_", " ")}"\n  vpc_id      = aws_vpc.{home}.id\n}}\n\n'
        f"{way_out(label, home, request)}"
    )


def _outside(text: str) -> str:
    for item in reversed(items(text)):
        if item.name == "vpc_config":
            text = text[: item.start].rstrip() + "\n" + text[item.end :].lstrip("\n")
    return text


def _rights(kind: str, role: str, subnets: list[str]) -> str:
    if kind == FUNCTION:
        return (
            f'resource "aws_iam_role_policy_attachment" "{role}_network" {{\n'
            f'  role       = aws_iam_role.{role}.name\n  policy_arn = "{VPC_RIGHTS}"\n}}'
        )
    places = ", ".join(f"{name}.arn" for name in subnets)
    return f"""resource "aws_iam_role_policy" "{role}_network" {{
  role = aws_iam_role.{role}.id
  policy = jsonencode({{
    Version = "2012-10-17"
    Statement = [
      {{
        Effect = "Allow"
        Action = [
          "ec2:CreateNetworkInterface",
          "ec2:DeleteNetworkInterface",
          "ec2:DescribeDhcpOptions",
          "ec2:DescribeNetworkInterfaces",
          "ec2:DescribeSecurityGroups",
          "ec2:DescribeSubnets",
          "ec2:DescribeVpcs",
        ]
        Resource = "*"
      }},
      {{
        Effect    = "Allow"
        Action    = "ec2:CreateNetworkInterfacePermission"
        Resource  = "arn:aws:ec2:*:*:network-interface/*"
        Condition = {{ StringEquals = {{ "ec2:Subnet" = [{places}] }} }}
      }},
    ]
  }})
}}"""


def _way_in(blocks: list[hcl.Block], label: str, group: str) -> list[str]:
    found: list[str] = []
    for block in blocks:
        engine = re.search(r'\bengine\s*=\s*"([^"]+)"', block.text)
        port = next((number for name, number in PORTS.items() if engine and name in engine[1]), None)
        theirs = re.search(rf"\b{GROUP}\.([\w-]+)\.id", block.text)
        if block.kind == "resource" and block.labels[0] in IN_PRIVATE and port and theirs:
            found.append(
                f'resource "{INGRESS}" "{theirs[1]}_from_{label}" {{\n'
                f"  security_group_id            = {GROUP}.{theirs[1]}.id\n"
                f'  description                  = "From {label.replace("_", " ")}"\n'
                f'  ip_protocol                  = "tcp"\n  from_port                    = {port}\n'
                f"  to_port                      = {port}\n  referenced_security_group_id = {group}.id\n}}"
            )
    return found


def with_network(code: str, request: str, fresh: Collection[str]) -> str:
    asked = goes_inside(request, {block.labels[0] for block in hcl.blocks(code) if block.kind == "resource"})
    place = _network_of(hcl.blocks(code))
    for block in hcl.blocks(code) if place else ():
        inside = block.kind == "resource" and block.labels[0] in CALLED and "vpc_config" in block.text
        if block.address not in fresh or not (inside or block.labels[0] in asked) or not place:
            continue
        now = next(it for it in hcl.blocks(code) if it.address == block.address)
        code = code[: now.start] + _outside(now.text) + code[now.end :]
        blocks = hcl.blocks(code)
        kind, label = block.labels
        role = re.search(r"\baws_iam_role\.([\w-]+)\.arn", block.text)
        group, text = _group_for(blocks, fresh, label, place[0], request)
        listed = ", ".join(f"{name}.id" for name in place[1])
        names = "subnet_ids" if kind == FUNCTION else "subnets"
        around = f"    vpc_id = aws_vpc.{place[0]}.id\n" if kind == BUILD else ""
        now = next(it for it in hcl.blocks(code) if it.address == block.address)
        body = now.text.rstrip().removesuffix("}").rstrip()
        config = (
            f"\n\n  vpc_config {{\n{around}    {names} = [{listed}]\n    security_group_ids = [{group}.id]\n  }}\n}}"
        )
        code = code[: now.start] + body + config + code[now.end :]
        rights = _rights(kind, role[1], place[1]) if role and f"{role[1]}_network" not in code else ""
        more = [text, rights, *(_way_in(blocks, label, group) if kind == FUNCTION else ())]
        code = hcl.splice(code, "\n\n".join(filter(None, more)))
    return code


def _third(code: str, second: hcl.Block) -> tuple[str, str] | None:
    label = second.labels[1].removesuffix("_b") + "_c"
    places = {found for block in hcl.blocks(code) if (found := range_of(block)) and block.labels[:1] == (SUBNET,)}
    own = range_of(second)
    if own is None or not second.labels[1].endswith("_b") or ".names[1]" not in second.text:
        return None
    if f"{SUBNET}.{label}" in {block.address for block in hcl.blocks(code)}:
        return label, ""
    at = int(own.network_address) + own.num_addresses
    after = network(f"{own.network_address + own.num_addresses}/{own.prefixlen}") if at < 2**32 else None
    if after is None or any(after.overlaps(other) for other in places):
        return None
    text = hcl.renamed(second.text, SUBNET, second.labels[1], label).replace(".names[1]", ".names[2]")
    return label, text.replace(str(own), str(after))


def range_of(block: hcl.Block) -> IPv4Network | None:
    found = hcl.settings(block.text).get("cidr_block")
    return network(block.text[found[0] : found[1]]) if found else None


def with_a_zone_for_each(code: str, fresh: Collection[str]) -> str:
    for block in reversed([it for it in hcl.blocks(code) if it.labels[:1] == (CLUSTER,) and it.address in fresh]):
        brokers = re.search(r"\bnumber_of_broker_nodes\s*=\s*(\d+)", block.text)
        listed = re.search(r"\bclient_subnets\s*=\s*\[([^\]]*)\]", block.text)
        names = re.findall(rf"\b{SUBNET}\.([\w-]+)\.id", listed[1]) if listed else []
        if not brokers or not listed or len(names) != 2 or int(brokers[1]) % 2 == 0:
            continue
        second = next((it for it in hcl.blocks(code) if it.address == f"{SUBNET}.{names[1]}"), None)
        third = _third(code, second) if second and int(brokers[1]) % 3 == 0 else None
        if third is None:
            text = block.text.replace(brokers[0], brokers[0].replace(brokers[1], str(int(brokers[1]) + 1)))
        else:
            text = block.text.replace(listed[1], f"{listed[1].rstrip(', ')}, {SUBNET}.{third[0]}.id")
        code = code[: block.start] + text + code[block.end :]
        code = hcl.splice(code, third[1]) if third and third[1] else code
    return code


def _near(blocks: list[hcl.Block], home: hcl.Block) -> list[hcl.Block]:
    near = [home, *(block for block in blocks if hcl.mentions(home, block.address))]
    return [*near, *(block for block in blocks if any(hcl.mentions(it, block.address) for it in near))]


def _tied(blocks: list[hcl.Block], home: hcl.Block, tie: hcl.Block) -> str:
    text, near = tie.text, _near(blocks, home)
    for other, name in dict.fromkeys(re.findall(r"(?<![\w.])(aws_\w+)\.([a-z][\w-]*)", tie.text)):
        same = [block.labels[1] for block in blocks if block.labels[:1] == (other,)]
        if name not in same:
            same = [block.labels[1] for block in near if block.labels[:1] == (other,)] or same
            text = hcl.renamed(text, other, name, same[0]) if len(same) == 1 else ""
    return text


def _is_outside(server: hcl.Block) -> bool:
    return re.search(r"associate_public_ip_address\s*=\s*true", server.text) is not None


def with_its_server(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    servers = [block.address for block in blocks if block.labels[:1] == ("aws_instance",) and _is_outside(block)]
    for block in reversed([it for it in blocks if it.labels[:1] == (ADDRESS,) and it.address in fresh]):
        used = any(hcl.mentions(it, block.address) for it in blocks if it.labels and it.labels[0] in HOLDS_ADDRESS)
        if len(servers) == 1 and not used and not {"instance", "network_interface"} & hcl.settings(block.text).keys():
            text = hcl.with_setting(block.text, "instance", f"{servers[0]}.id")
            code = code[: block.start] + text + code[block.end :]
    return code


def _subject(tie: hcl.Block) -> str:
    owner = rf"(?:aws_iam_role|{GROUP}|aws_s3_bucket)\.[\w-]+"
    found = re.search(rf"\b(?:role|security_group_id|bucket)\s*=\s*({owner})\.", tie.text)
    return found[1] if found else ""


def _still_needs(blocks: list[hcl.Block], home: hcl.Block, tie: hcl.Block) -> bool:
    have, subject = {block.address for block in blocks}, _subject(tie)
    refs = {f"{kind}.{name}" for kind, name in re.findall(r"(?<![\w.])(aws_\w+)\.([a-z][\w-]*)", tie.text)}
    alike = "_policy" if tie.labels[0] in OWN_RIGHTS else tie.labels[0]
    done = any(alike in it.labels[0] and hcl.mentions(it, subject) for it in blocks if it.kind == "resource")
    return bool(subject) and hcl.mentions(home, subject) and not done and refs <= have and tie.address not in have


def _is_missed(blocks: list[hcl.Block], home: hcl.Block, tie: hcl.Block) -> bool:
    have = {block.address for block in blocks}
    refs = {f"{kind}.{name}" for kind, name in re.findall(r"(?<![\w.])(aws_\w+)\.([a-z][\w-]*)", tie.text)}
    there = any(block.labels[:1] == tie.labels[:1] for block in blocks)
    return tie.labels[0] == NOTHING_WITHOUT.get(home.labels[0]) and not there and refs <= have


def with_the_rest(library: Library, code: str, before: str) -> str:
    known = {block.address for block in hcl.blocks(before)}
    fresh = {block.address for block in hcl.blocks(code)} - known
    for home in [block for block in hcl.blocks(code) if block.address in fresh and block.kind == "resource"]:
        if home.labels[0] not in library.examples.texts:
            continue
        blocks = hcl.blocks(code)
        stack = [block.address for block in blocks]
        for tie in hcl.blocks(library.examples.of(home.labels[0], home.labels[1], stack)):
            kind = tie.labels[0] if tie.kind == "resource" else ""
            wanted = (
                kind == VERSIONS
                or kind == NOTHING_WITHOUT.get(home.labels[0])
                or (kind in {*OWN_RIGHTS, INGRESS, EGRESS} and _subject(tie) in fresh)
            )
            if wanted and (_is_missed(blocks, home, tie) or _still_needs(blocks, home, tie)):
                code = hcl.splice(code, tie.text)
    return code


def with_ties(library: Library, code: str, fresh: Collection[str]) -> str:
    for home in [block for block in hcl.blocks(code) if block.address in fresh and block.kind == "resource"]:
        kind, label = home.labels
        blocks = hcl.blocks(code)
        have = {block.labels[0] for block in blocks if block.kind == "resource"}
        known = kind in library.examples.texts
        example = library.examples.of(kind, label, [block.address for block in blocks]) if known else ""
        for tie in hcl.blocks(example):
            if tie.kind == "resource" and tie.labels[0].endswith(TIES) and tie.labels[0] not in have:
                text = _tied(blocks, home, tie)
                if text and (home.address in text or _leads_to(blocks, home, text)):
                    code = hcl.splice(code, text)
    return with_its_server(code, fresh)


def _leads_to(blocks: list[hcl.Block], home: hcl.Block, text: str) -> bool:
    role = re.search(r"\baws_iam_role\.[\w-]+", text)
    return role is not None and any(block.address == role[0] for block in _near(blocks, home))
