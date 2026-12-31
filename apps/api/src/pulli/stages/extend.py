import re
from collections.abc import Collection, Iterable, Sequence
from ipaddress import IPv4Network

from pulli import hcl, managed, ranges, wishes
from pulli.intent import AskedSetting, Extra
from pulli.library import Library
from pulli.models.base import Prompt
from pulli.places import squeezed
from pulli.prompting import prompt, quoted
from pulli.repair_rule import Reason
from pulli.stages.flows import with_asked_stages, with_flows
from pulli.stages.inside import GROUP, VERSIONS, with_a_zone_for_each, with_network, with_the_rest, with_ties
from pulli.stages.keeping import items, merged
from pulli.stages.rights import with_artifacts, with_job_rights, with_rights
from pulli.stages.roles import with_roles, with_trust
from pulli.stages.wiring import (
    with_a_schedule,
    with_a_way_in,
    with_a_way_out,
    with_alarms,
    with_doors,
    with_https,
    with_its_targets,
    with_two_zones_outside,
)
from pulli.state import Round, RunState

MOST_LINKS = 5
FAST_DISK = {'"io1"', '"io2"'}
FAST_DISK_NEEDS = {"allocated_storage": 100, "iops": 1000}
REFERENCE = r"(?<![\w.\"])(aws_\w+)\.([a-z]\w*)"
LOOKUP = r"(?<![\w.])data\.(aws_\w+)\.([a-z][\w-]*)"
ZONE_OF, A_ZONE = (
    r"(?<![\w.])aws_instance\.([\w-]+)\.availability_zone\b",
    "data.aws_availability_zones.available.names[0]",
)
ATTACHED, DATABASE = "aws_iam_role_policy_attachment", "aws_db_instance"
WITH_ITS_NEIGHBOUR = {
    "aws_iam_group",
    "aws_iam_instance_profile",
    "aws_iam_role",
    "aws_iam_role_policy",
    "aws_iam_user",
    ATTACHED,
}
WRITTEN_BY_THE_MODEL = "aws_iam_"
WRITTEN_BY_PULLI = {"aws_vpc"}
NEVER_OPENS = {"bucket", "description", "identifier", "name", "tags"}
ROLE = "aws_iam_role"
FUNCTION, EXAMPLE_PACKAGE = "aws_lambda_function", '"resize.zip"'
COMPANION = r"\b(aws_iam_role|aws_security_group)\.{}(?![\w-])"
FAMILY = r"(aws_\w+_(subnet_group|parameter_group|option_group))\.[\w-]+\.\w+"
STEM = 5
SIZES = ("node_type", "instance_type", "instance_class", "engine_version")
EVERYWHERE = {word[:5] for word in ("block", "config", "configuration", "options", "settings", "specification", "rule")}
LEADS_TO = r'records\s*=\s*\[\s*(?:"\$\{{)?{}\.'
RECORD, NO_ADDRESS = "aws_route53_record", '"192.0.2.10"'
REACHED_BY = {
    "aws_cloudfront_distribution": ("domain_name", "hosted_zone_id"),
    "aws_lb": ("dns_name", "zone_id"),
    "aws_alb": ("dns_name", "zone_id"),
    "aws_elb": ("dns_name", "zone_id"),
    "aws_elastic_beanstalk_environment": ("cname", ""),
    "aws_eip": ("public_ip", ""),
    "aws_lightsail_static_ip": ("ip_address", ""),
}
OWN_NAME = r"name|identifier|bucket|(?:alarm|cluster|function|table|vault|topic|stream|domain)_(?:name|identifier)"
PLACES, BUCKET = {"aws_subnet", "aws_vpc"}, "aws_s3_bucket"
PREFIXED = {"name": "name_prefix", "bucket": "bucket_prefix", "identifier": "identifier_prefix"}


def described(library: Library, request: str, kind: str) -> str:
    provider = library.provider
    return f"The settings of {kind}:\n{provider.sketch(kind, request)}" if kind in provider.kinds else ""


def _listed(library: Library, request: str, wanted: Sequence[wishes.Wish], blocks: dict[str, hcl.Block]) -> list[str]:
    parts: list[str] = []
    for number, wish in enumerate(wanted, 1):
        if isinstance(wish, Extra):
            example = library.examples.of(wish.type, wish.name, blocks)
            parts.append(f"{number}. {wish.address}, for these words of the request: {quoted(wish.asked)}")
            parts.append(described(library, request, wish.type))
            if example:
                parts.append(f"A tested example of it:\n```hcl\n{example}\n```")
        else:
            block = blocks[wish.address]
            shape = library.provider.sketch(wish.address.split(".")[0], request, only=wish.setting)
            parts.append(
                f"{number}. {wish.address} again, whole, with a {wish.setting} block, "
                f"for these words of the request: {quoted(wish.asked)}"
            )
            parts.append(f"As it is now:\n```hcl\n{block.text}\n```\nThe block to add has this form:\n{shape}")
    return [part for part in parts if part]


def to_write(state: RunState) -> tuple[wishes.Wish, ...]:
    code = state.standing.code or "" if state.rounds and state.current < len(state.rounds) else ""
    pending = wishes.unmet(state.intent, code, state.given_up)
    return tuple(wish for wish in pending if isinstance(wish, Extra) or wish.value is None)


def extension_prompt(library: Library, state: RunState, code: str, wanted: Sequence[wishes.Wish]) -> Prompt:
    blocks = {block.address: block for block in hcl.blocks(code)}
    have = "\n".join(f"- {address}" for address in blocks) or "- nothing yet"
    parts = [
        f"<request>\n{quoted(state.request)}\n</request>",
        f"The stack has these already:\n{have}",
        "Write these:",
        *_listed(library, state.request, wanted, blocks),
    ]
    return prompt("extend", "\n\n".join(parts))


def with_settings(code: str, wanted: Iterable[AskedSetting]) -> str:
    for wish in wanted:
        block = next((item for item in hcl.blocks(code) if item.address == wish.address), None)
        if block is None or wish.value is None:
            continue
        text = block.text
        old, new = _address_range(text), ranges.network(wish.value)
        if wish.id.startswith("aws_vpc.") and wish.setting == "cidr_block" and old and new:
            code = ranges.moved(code, old, new)
            continue
        if instead := PREFIXED.get(wish.setting):
            text = _without_setting(text, instead)
        text = hcl.with_setting(text, wish.setting, wish.value)
        if wish.id == f"{wish.address}.storage_type" and wish.address.startswith("aws_db_instance."):
            text = _with_room(text, wish.value)
        code = code[: block.start] + text + code[block.end :]
    return code


def _with_room(text: str, disk: str) -> str:
    for name, least in FAST_DISK_NEEDS.items() if disk in FAST_DISK else ():
        place = hcl.settings(text).get(name)
        now = text[place[0] : place[1]].strip() if place else "0"
        if now.isdigit() and int(now) < least:
            text = hcl.with_setting(text, name, str(least))
    return text


def _address_range(text: str) -> IPv4Network | None:
    place = hcl.settings(text).get("cidr_block")
    return ranges.network(text[place[0] : place[1]]) if place else None


def _without_setting(text: str, name: str) -> str:
    place = hcl.settings(text).get(name)
    if place is None:
        return text
    start = text.rfind("\n", 0, place[0])
    return text[:start] + text[place[1] :]


def _at_their_address(answer: str, extras: Sequence[Extra], known: Collection[str]) -> str:
    for extra in extras:
        found = [block for block in hcl.blocks(answer) if block.kind == "resource" and block.type == extra.type]
        fresh = [block for block in found if block.address not in known]
        if fresh and extra.address not in {block.address for block in fresh}:
            wanted = {item.address for item in extras}
            free = next((block for block in fresh if block.address not in wanted), None)
            if free:
                answer = hcl.renamed(answer, extra.type, free.labels[1], extra.name)
    return answer


def _connected(blocks: Sequence[hcl.Block], roots: Collection[str]) -> list[hcl.Block]:
    near = {block.address for block in blocks if block.address in roots}
    grown = True
    while grown:
        more = {
            block.address
            for block in blocks
            if block.address not in near
            and any(
                hcl.mentions(block, other.address) or hcl.mentions(other, block.address)
                for other in blocks
                if other.address in near
            )
        }
        near |= more
        grown = bool(more)
    return [block for block in blocks if block.address in near]


def _linked(mine: str, new: str, fresh: Collection[str], blocks_to_add: Collection[str]) -> str:
    if blocks_to_add:
        mine = merged(mine, new, tuple(blocks_to_add))
    have = {item.name for item in items(mine)}
    for item in items(new):
        text = new[item.start : item.end].strip()
        points_there = any(hcl.mentions(hcl.Block("", (), text, 0, 0, True), address) for address in fresh)
        if points_there and squeezed(text) not in squeezed(mine) and (item.nested or item.name not in have):
            mine = f"{mine.rstrip().removesuffix('}').rstrip()}\n\n  {text}\n}}"
    return mine


def extended(code: str, answer: str, wanted: Sequence[wishes.Wish]) -> str:
    known = {block.address: block for block in hcl.blocks(code)}
    extras = [wish for wish in wanted if isinstance(wish, Extra)]
    answer = _at_their_address(answer, extras, known)
    theirs = [block for block in hcl.blocks(answer) if block.closed and block.kind in {"resource", "data", "locals"}]
    fresh = _connected([block for block in theirs if block.address not in known], {item.address for item in extras})
    names = {block.address for block in fresh}
    changes: list[str] = []
    for block in theirs:
        if mine := known.get(block.address):
            add = [wish.setting for wish in wanted if isinstance(wish, AskedSetting) and wish.address == block.address]
            text = _linked(mine.text, block.text, names, add)
            if squeezed(text) != squeezed(mine.text):
                changes.append(text)
    once = dict.fromkeys([*changes, *(block.text for block in fresh)])
    return hcl.splice(code, "\n\n".join(once)) if once else code


def additions(before: str, after: str) -> list[hcl.Block]:
    known = {block.address for block in hcl.blocks(before)}
    return [block for block in hcl.blocks(after) if block.address not in known]


def without(code: str, before: str, dropped: Collection[str]) -> str:
    gone = set(dropped)
    fresh = additions(before, code)
    grown = True
    while grown:
        more = {
            block.address
            for block in fresh
            if block.address not in gone and any(hcl.mentions(block, address) for address in gone)
        }
        gone |= more
        grown = bool(more)
    return hcl.without(code, [block for block in fresh if block.address in gone])


def _missing(code: str, before: str) -> list[tuple[str, str]]:
    have = {block.address for block in hcl.blocks(code)}
    known = {block.address: squeezed(block.text) for block in hcl.blocks(before)}
    fresh = [block for block in hcl.blocks(code) if known.get(block.address) != squeezed(block.text)]
    found = dict.fromkeys(pair for block in fresh for pair in re.findall(REFERENCE, block.text))
    return [(kind, label) for kind, label in found if f"{kind}.{label}" not in have]


def _pointed_elsewhere(code: str, before: str, kind: str, label: str, instead: str) -> str:
    fresh = {block.address for block in additions(before, code)}
    for block in reversed(hcl.blocks(code)):
        if block.address in fresh:
            code = code[: block.start] + hcl.renamed(block.text, kind, label, instead) + code[block.end :]
    return code


def _is_taken(blocks: Sequence[hcl.Block], role: hcl.Block) -> bool:
    users = [block for block in blocks if block.address != role.address and hcl.mentions(block, role.address)]
    return role.type in {ROLE, GROUP} and any(not re.search("_policy|_rule", it.type) for it in users)


def _in_its_place(code: str, before: str, kind: str, labels: Sequence[str]) -> list[str]:
    known = hcl.blocks(before)
    same = [block.labels[1] for block in known if block.labels[:1] == (kind,) and not _is_taken(known, block)]
    if kind == "aws_subnet":
        return [name for name in same if "private" in name] or same
    used = any(hcl.mentions(block, f"{kind}.{name}") for block in additions(before, code) for name in same)
    return same if kind == "aws_vpc" or (len(same) == len(labels) == 1 and not used) else []


def ready(library: Library, code: str, pending: Sequence[wishes.Wish]) -> str:
    for wish in pending:
        if isinstance(wish, Extra) and not wishes.met(wish, code):
            have = [block.address for block in hcl.blocks(code)]
            text = library.examples.of(wish.type, wish.name, have) if wish.type in WRITTEN_BY_PULLI else None
            role = next((name.split(".")[1] for name in have if name.startswith("aws_iam_role.")), None)
            if role and wish.type == managed.ATTACHMENT:
                text = managed.attachment(
                    wish.name, wish.asked, wish.name if f"aws_iam_role.{wish.name}" in have else role
                )
            code = hcl.splice(code, text) if text else code
    return finished(code, pending)


def finished(code: str, pending: Sequence[wishes.Wish], request: str = "", before: str = "") -> str:
    extras = {wish.address for wish in pending if isinstance(wish, Extra)}
    settings = [wish for wish in pending if isinstance(wish, AskedSetting) and wish.address in extras and wish.value]
    code = with_roles(with_settings(code, settings), request, {block.address for block in hcl.blocks(before)})
    fresh = {block.address for block in additions(before, code)}
    code = with_references(_with_its_package(with_a_schedule(code, request, fresh), fresh), fresh)
    code = with_flows(code, request, fresh)
    code = with_targets(with_job_rights(with_rights(with_trust(code), request, extras), fresh), fresh)
    code = with_alarms(code, fresh)
    code = with_artifacts(with_network(code, request, fresh), request, fresh)
    code = with_two_zones_outside(code, request, fresh)
    code = with_doors(with_its_targets(with_a_way_out(code, request, fresh), request, fresh), fresh)
    code = with_a_way_in(code, fresh)
    return with_one_for_each_bucket(with_a_zone_for_each(code, fresh), fresh)


def _with_its_package(code: str, fresh: Collection[str]) -> str:
    for block in reversed(hcl.blocks(code)):
        if block.address in fresh and block.type == FUNCTION:
            package = f'"{block.labels[1].replace("_", "-")}.zip"'
            code = code[: block.start] + block.text.replace(EXAMPLE_PACKAGE, package) + code[block.end :]
    return code


def with_one_for_each_bucket(code: str, fresh: Collection[str]) -> str:
    first: dict[str, hcl.Block] = {}
    for block in [it for it in hcl.blocks(code) if it.labels[:1] == (VERSIONS,)]:
        bucket = re.search(r"\baws_s3_bucket\.[\w-]+", block.text)
        kept = first.setdefault(bucket[0] if bucket else block.address, block)
        if kept is not block and block.address in fresh:
            again = next(it for it in hcl.blocks(code) if it.address == block.address)
            code = re.sub(rf"\b{re.escape(block.address)}(?![\w-])", kept.address, hcl.without(code, [again]))
    return code


def with_references(code: str, fresh: Collection[str]) -> str:
    named: dict[str, list[tuple[hcl.Block, str]]] = {}
    for block in hcl.blocks(code):
        for name, (start, end) in hcl.settings(block.text).items() if block.kind == "resource" else ():
            if re.fullmatch(OWN_NAME, name) and re.fullmatch(r'"[^"$]+"', value := block.text[start:end].strip()):
                named.setdefault(value, []).append((block, name))
    for block in reversed(hcl.blocks(code)):
        text = block.text
        for name, (start, end) in reversed(hcl.settings(text).items()) if block.address in fresh else ():
            about = set(name.split("_")) - {"id", "identifier", "name"}
            found = [
                (other, setting)
                for other, setting in named.get(text[start:end].strip(), ())
                if other.address != block.address and about and about & set(other.type.split("_")[1:])
            ]
            if (
                len(found) == 1
                and name.endswith(("_name", "_identifier"))
                and not hcl.mentions(found[0][0], block.address)
            ):
                text = f"{text[:start]}{found[0][0].address}.{found[0][1]}{text[end:]}"
        code = code[: block.start] + text + code[block.end :]
    return code


def with_targets(code: str, fresh: Collection[str]) -> str:
    blocks = hcl.blocks(code)
    places = [block for block in blocks if block.kind == "resource" and block.type in REACHED_BY]
    for block in reversed(blocks):
        if block.address not in fresh or block.type != RECORD or '"A"' not in block.text:
            continue
        named = [item for item in places if re.search(LEADS_TO.format(re.escape(item.address)), block.text)]
        near = named or (places if NO_ADDRESS in block.text else [])
        if not near:
            continue
        place = min(near, key=lambda item: list(REACHED_BY).index(item.type))
        name, zone = REACHED_BY[place.type]
        text = _without_setting(_without_setting(block.text, "records"), "ttl")
        if zone:
            text = f"""{text.rstrip().removesuffix("}").rstrip()}

  alias {{
    name                   = {place.address}.{name}
    zone_id                = {place.address}.{zone}
    evaluate_target_health = {"false" if "cloudfront" in name or "hosted" in zone else "true"}
  }}
}}"""
        else:
            text = hcl.with_setting(hcl.with_setting(text, "ttl", "300"), "records", f"[{place.address}.{name}]")
            text = hcl.with_setting(text, "type", '"CNAME"') if name == "cname" else text
        code = code[: block.start] + text + code[block.end :]
    return code


def with_room(code: str) -> str:
    for block in reversed(hcl.blocks(code)):
        place = hcl.settings(block.text).get("storage_type") if block.labels[:1] == ("aws_db_instance",) else None
        if place:
            text = _with_room(block.text, block.text[place[0] : place[1]].strip())
            code = code[: block.start] + text + code[block.end :]
    return code


def _has_no_home(block: hcl.Block) -> bool:
    return block.type in {"aws_iam_role_policy", ATTACHED}


def _of_its_neighbour(library: Library, fresh: Sequence[hcl.Block], kind: str, label: str, have: Sequence[str]) -> str:
    for block in fresh:
        home = library.examples.home_of(block.type) if block.kind == "resource" else None
        itself = home == block.type
        if home and (itself or not _has_no_home(block)) and hcl.mentions(block, f"{kind}.{label}"):
            name = block.labels[1] if itself else library.examples.label_in(home)
            tested = hcl.blocks(library.examples.of(home, name, have))
            example = [it for it in tested if it.labels[:1] == (kind,)]
            if same := next((it for it in example if it.labels[1] == label), example[0] if example else None):
                roles = [it for it in tested if kind == ATTACHED and it.labels[:1] == (ROLE,)]
                own = [it.text for it in roles if hcl.mentions(same, it.address) and it.labels[1] == same.labels[1]]
                text = hcl.renamed("\n\n".join((same.text, *own)), kind, same.labels[1], label)
                text = text.replace(f'"{ROLE}" "{same.labels[1]}"', f'"{ROLE}" "{label}"') if not itself else text
                return text if itself else re.sub(COMPANION.format(re.escape(same.labels[1])), rf"\1.{label}", text)
    return ""


def _with_closed_buckets(library: Library, before: str, code: str) -> str:
    for bucket in [block for block in additions(before, code) if block.labels[:1] == (BUCKET,)]:
        blocks = hcl.blocks(code)
        beside = {
            block.type: block.labels[1]
            for block in blocks
            if block.kind == "resource" and hcl.mentions(block, bucket.address)
        }
        have = [block.address for block in blocks if block.address != bucket.address]
        tested = hcl.blocks(library.examples.of(BUCKET, bucket.labels[1], have))
        lacking = "\n\n".join(it.text for it in tested if it.type != BUCKET and it.type not in beside)
        for kind, label in beside.items():
            lacking = hcl.renamed(lacking, kind, bucket.labels[1], label)
        code = hcl.splice(code, lacking) if lacking else code
    return code


def _brought(library: Library, fresh: Sequence[hcl.Block], code: str, kind: str, label: str) -> str:
    have = [block.address for block in hcl.blocks(code)]
    if kind == DATABASE:
        return library.patterns.database(label, next((it.split(".")[1] for it in have if it[:8] == "aws_vpc."), "main"))
    if kind in WITH_ITS_NEIGHBOUR:
        return _of_its_neighbour(library, fresh, kind, label, ())
    if kind.startswith(WRITTEN_BY_THE_MODEL):
        return ""
    return _of_its_neighbour(library, fresh, kind, label, have) or library.examples.of(kind, label, have)


def _tied_to_nothing(block: hcl.Block, have: Collection[str]) -> bool:
    server = re.search(r"\baws_instance\.[\w-]+", block.text)
    return block.address.startswith("aws_volume_attachment.") and server is not None and server[0] not in have


def _value_of(text: str, name: str) -> str | None:
    found = hcl.settings(text).get(name)
    return text[slice(*found)].strip() if found else None


def _with_tested_sizes(block: hcl.Block, tested: hcl.Block, asked: Collection[tuple[str, str]], request: str) -> str:
    text, said = block.text, set(re.findall(r"[a-z0-9]+", request.lower()))
    if _value_of(text, "engine") != _value_of(tested.text, "engine"):
        return text
    if _value_of(text, "cluster_type") == '"multi-node"' and _value_of(text, "number_of_nodes") is None:
        text = hcl.with_setting(text, "cluster_type", '"single-node"')
    for name in SIZES:
        now, before = _value_of(text, name), _value_of(tested.text, name)
        words = {word for word in re.findall(r"[a-z0-9]+", (now or "").lower()) if len(word) > 1}
        if now and before and now != before and (block.address, name) not in asked and not words & said:
            text = hcl.with_setting(text, name, before)
    return text


def _says_what_was_asked(body: str, said: Collection[str]) -> bool:
    values = [re.findall(r"[A-Z]?[a-z]+|[A-Z]+", value) for value in re.findall(r'"([A-Za-z_-]+)"', body)]
    return any(len(words) > 1 and {word.lower()[:STEM] for word in words} <= set(said) for words in values)


def as_tested(library: Library, before: str, code: str, pending: Sequence[wishes.Wish], request: str) -> str:
    asked = {(wish.address, wish.setting) for wish in pending if isinstance(wish, AskedSetting)}
    said = {word[:STEM] for word in re.findall(r"[a-z0-9]+", request.lower())}
    have = {block.address for block in hcl.blocks(code)}
    for block in reversed(additions(before, code)):
        kind = block.type if block.kind == "resource" else ""
        if kind not in library.examples.texts:
            continue
        tested = next(it for it in hcl.blocks(library.examples.texts[kind]) if it.labels[:1] == (kind,))
        known, text = {item.name for item in items(tested.text)}, _with_tested_sizes(block, tested, asked, request)
        shape = library.provider.kinds[kind]
        needed = {name for name, item in shape.items() if isinstance(item, list) and item[0]}
        for item in reversed(items(text)):
            words = {word[:STEM] for word in item.name.split("_")} - EVERYWHERE
            body = text[item.start : item.end]
            used = any(name in have for name in re.findall(r"\baws_\w+\.[\w-]+", body))
            if (
                not item.nested
                or item.name in known | needed
                or words & said
                or _says_what_was_asked(body, said)
                or used
                or (block.address, item.name) in asked
            ):
                continue
            text = text[: item.start].rstrip() + "\n" + text[item.end :].lstrip("\n")
        code = code[: block.start] + text + code[block.end :]
    fresh = {block.address for block in additions(before, code)}
    return with_https(library.examples.of, with_asked_stages(code, request, fresh), request, fresh)


def _services(role: hcl.Block) -> set[str]:
    return set(re.findall(r'"([\w.-]+\.amazonaws\.com)"', role.text))


def _called_apart(block: hcl.Block, label: str, instead: str) -> str:
    return hcl.renamed(hcl.renamed(block.text, ROLE, label, instead), block.type, label, instead)


def _with_its_own(library: Library, before: str, code: str) -> str:
    known = hcl.blocks(before)
    taken = [block for block in known if block.labels[:1] == (ROLE,) and _is_taken(known, block)]
    taken += [block for block in known if block.labels[:1] in {(GROUP,), (f"aws_default_{GROUP[4:]}",)}]
    roles: list[hcl.Block] = []
    for block in reversed(additions(before, code)):
        kind = block.type if block.kind == "resource" else ""
        if kind not in library.examples.texts or kind.startswith(WRITTEN_BY_THE_MODEL):
            continue
        example = hcl.blocks(library.examples.of(*block.labels))
        tested = next((it for it in example if it.address == block.address), block)
        text = block.text
        trusted = {it.address: _services(it) for it in example if it.labels[:1] == (ROLE,)}
        strange = [
            it
            for it in hcl.blocks(code)
            if it.labels[:1] == (ROLE,)
            and it not in taken
            and _services(it)
            and any(own and not own & _services(it) for own in trusted.values() if hcl.mentions(block, it.address))
        ]
        for theirs in [it for it in (*taken, *strange) if hcl.mentions(block, it.address)]:
            needed = ROLE if theirs.type == ROLE else GROUP
            own = re.search(rf"\b{needed}\.[\w-]+", tested.text)
            if own and own[0] == theirs.address and theirs in strange:
                label = f"{block.labels[1]}_{kind.split('_')[-1]}"
                apart = [
                    it for it in example if (it is not tested and hcl.mentions(it, own[0])) or it.address == own[0]
                ]
                roles += hcl.blocks("\n\n".join(_called_apart(it, own[0].split(".")[1], label) for it in apart))
                text = re.sub(rf"\b{re.escape(own[0])}(?![\w-])", f"{ROLE}.{label}", text)
            elif own and own[0] not in {it.address for it in known}:
                text = re.sub(rf"\b{re.escape(theirs.address)}(?![\w-])", own[0], text)
                roles += [it for it in example if it.address == own[0] and needed == ROLE]
        for name, (start, end) in reversed(hcl.settings(text).items()):
            theirs = re.fullmatch(FAMILY, text[start:end].strip())
            tested_one = hcl.settings(tested.text).get(name)
            own = re.fullmatch(FAMILY, tested.text[slice(*tested_one)].strip()) if tested_one and theirs else None
            if theirs and own and own[1] != theirs[1] and own[2] == theirs[2]:
                text = text[:start] + own[0] + text[end:]
        code = code[: block.start] + text + code[block.end :]
    have = {block.address for block in hcl.blocks(code)}
    own_roles = {role.address: role.text for role in roles if role.address not in have}
    return hcl.splice(code, "\n\n".join(own_roles.values())) if own_roles else code


def completed(library: Library, before: str, code: str) -> str:
    code = _with_its_own(library, before, code)
    written = {block.type for block in additions(before, code) if block.kind == "resource"}
    left_alone = written & (WITH_ITS_NEIGHBOUR - {ATTACHED})
    for _ in range(MOST_LINKS):
        missing = [pair for pair in _missing(code, before) if pair[0] in library.provider.kinds]
        old = code
        if {kind for kind, _ in missing} & PLACES and not any(
            block.labels[:1] == ("aws_vpc",) for block in hcl.blocks(code)
        ):
            code = hcl.splice(code, library.patterns.network())
            missing = [pair for pair in _missing(code, before) if pair[0] in library.provider.kinds]
        for kind in dict.fromkeys(kind for kind, _ in missing):
            labels = [label for other, label in missing if other == kind]
            if instead := _in_its_place(code, before, kind, labels):
                for at, label in enumerate(labels):
                    code = _pointed_elsewhere(code, before, kind, label, instead[at % len(instead)])
                continue
            if kind in left_alone:
                continue
            fresh = additions(before, code)
            for label in labels:
                have = {block.address for block in hcl.blocks(code)}
                text = _brought(library, fresh, code, kind, label)
                known = [it for it in hcl.blocks(text) if it.address in have or _tied_to_nothing(it, have)]
                code = hcl.splice(code, hcl.without(text, known))
        if code == old:
            break
    code = with_the_rest(library, code, before)
    code = with_ties(library, code, {block.address for block in additions(before, code)})
    return _with_closed_buckets(library, before, code)


def with_lookups(library: Library, code: str) -> str:
    have = {block.address for block in hcl.blocks(code)}
    for server in set(re.findall(ZONE_OF, code)):
        if f"aws_instance.{server}" not in have:
            code = code.replace(f"aws_instance.{server}.availability_zone", A_ZONE)
    for kind, label in dict.fromkeys(re.findall(LOOKUP, code)):
        block = library.examples.lookups.get(kind)
        if block is not None and f"data.{kind}.{label}" not in have:
            code = hcl.splice(code, hcl.renamed(block.text, kind, block.labels[1], label))
    return code


def tries(state: RunState) -> list[Round]:
    after = state.rounds[state.current + 1 :]
    return [item for item in after if item.adds and item.accepted is False]


def carried(state: RunState) -> str:
    standing = state.standing.code or ""
    pending = wishes.unmet(state.intent, standing, state.given_up)
    code = with_settings(standing, (wish for wish in pending if isinstance(wish, AskedSetting)))
    failed = tries(state)
    last = failed[-1].code if failed else None
    if last is None:
        return code
    kept = {wish.address for wish in pending if isinstance(wish, Extra)}
    asked = {wish.address for wish in wishes.of(state.intent) if isinstance(wish, Extra)}
    lost = {block.address for block in additions(standing, last)} & (asked - kept)
    return extended(code, without(last, standing, lost), pending)


def mended(state: RunState, answer: str, broken: Collection[str]) -> str:
    standing, code = state.standing.code or "", carried(state)
    pending = wishes.unmet(state.intent, standing, state.given_up)
    returned = {block.address for block in hcl.blocks(answer)}
    asked = {wish.address for wish in pending}
    last = without(code, standing, set(broken) - returned - asked)
    settled = with_settings(standing, (wish for wish in pending if isinstance(wish, AskedSetting)))
    return extended(settled, hcl.splice(last, answer), pending)


def _blocks_at(item: Round) -> dict[str, list[str]]:
    code, found = item.code or "", dict[str, list[str]]()
    for problem in item.problems:
        named = (problem.block or "").replace('"', "").removeprefix("resource ").replace(" ", ".")
        for block in hcl.blocks(code):
            inside = problem.line is not None and block.line <= problem.line <= block.last_line
            if block.address == named or (not named and inside):
                line = code.split("\n")[problem.line - 1] if problem.line else ""
                found.setdefault(block.address, []).append(f"{problem.summary} {problem.detail} {line}")
    return found


def _opened(library: Library, before: Round, item: Round) -> dict[str, list[str]]:
    if item.judged is None:
        return {}
    held = {dot.dot for dot in before.judged.dots if dot.state == "holds"} if before.judged else set[str]()
    found: dict[str, list[str]] = {}
    for result in (*item.judged.dots, *item.newcomer_results):
        if result.state != "open" or (result.dot not in held and result not in item.newcomer_results):
            continue
        slug, resource = result.dot.split("@", 1)
        lines = " ".join(check.line or "" for check in library.controls[slug].checks)
        for place in {resource, *(piece.resource for piece in result.evidence if piece.result != "pass")}:
            found.setdefault(place, []).append(lines)
    for loss in item.judged.losses:
        found.setdefault(loss.resource, []).append("")
    for name in set(before.judged.held if before.judged else ()) - set(item.judged.held):
        found.setdefault(name.split("@", 1)[1], []).append("")
    return found


def _named(item: Round, reasons: Sequence[Reason]) -> dict[str, list[str]]:
    said = " ".join(reason.message for reason in reasons)
    near = hcl.Block("", (), said, 0, 0, True)
    return {block.address: ["cidr_block"] for block in hcl.blocks(item.code or "") if hcl.mentions(near, block.address)}


def _touch(one: hcl.Block, other: hcl.Block) -> bool:
    return hcl.mentions(one, other.address) or hcl.mentions(other, one.address)


def from_examples(library: Library, state: RunState) -> str | None:
    standing, last = state.standing.code or "", tries(state)[-1]
    code = carried(state)
    blamed = _blocks_at(last) or _opened(library, state.standing, last)
    fresh = additions(standing, code)
    faulty = [block for block in fresh if block.address in blamed]
    have = [block.address for block in hcl.blocks(standing)]
    parts: list[str] = []
    gone = {block.address for block in faulty}
    for wish in wishes.unmet(state.intent, standing, state.given_up):
        mine = next((block for block in fresh if block.address == wish.address), None)
        if not isinstance(wish, Extra) or mine is None or not any(it is mine or _touch(mine, it) for it in faulty):
            continue
        if example := library.examples.of(wish.type, wish.name, have):
            parts.append(example)
            gone |= {wish.address, *(block.address for block in hcl.blocks(example))}
    if not parts:
        return None
    kept = hcl.without(code, [block for block in fresh if block.address in gone])
    tested = extended(kept, "\n\n".join(parts), wishes.unmet(state.intent, standing, state.given_up))
    there = {block.address for block in hcl.blocks(tested)}
    tested = without(tested, standing, gone - there)
    return None if squeezed(tested) == squeezed(code) else tested


def to_give_up(library: Library, state: RunState, item: Round, reasons: Sequence[Reason]) -> tuple[str, ...]:
    if not item.adds or not reasons:
        return ()
    pending = [wish for wish in wishes.of(state.intent) if wish.id in item.adds]
    writes = [wish for wish in pending if isinstance(wish, Extra) or wish.value is None]
    sets = [wish for wish in pending if wish not in writes and isinstance(wish, AskedSetting)]
    blamed = _blocks_at(item) or _opened(library, state.standing, item) or _named(item, reasons)
    near = [wish for wish in sets if wish.address in blamed]
    named = [wish for wish in near if any(wishes.names(text, wish.setting) for text in blamed[wish.address])]
    if named or not writes:
        return tuple(wish.id for wish in named or near or sets)
    blocks = additions(state.standing.code or "", item.code or "")
    if blamed and blamed.keys().isdisjoint(block.address for block in blocks):
        places = {block.address: block for block in hcl.blocks(item.code or "")}
        about = [places[name] for name in blamed if name in places]
        risky = [wish for wish in sets if wish.setting not in NEVER_OPENS and wish.address in places]
        if risky := [
            wish
            for wish in risky
            if wish.address in blamed or any(_touch(places[wish.address], other) for other in about)
        ]:
            return tuple(wish.id for wish in risky)
    if not tries(state):
        return ()
    faulty = [block for block in blocks if block.address in blamed]
    beside = {
        wish.address
        for wish in writes
        for block in blocks
        if block.address == wish.address and any(_touch(block, other) for other in faulty)
    }
    guilty = [wish.id for wish in writes if wish.address in blamed]
    guilty = guilty or [wish.id for wish in writes if wish.address in beside or not wishes.met(wish, item.code or "")]
    return tuple([wish.id for wish in near] + guilty or [wish.id for wish in pending])
