import re
from collections.abc import Iterable, Sequence
from ipaddress import ip_network

from pulli.intent import Bucket, Database, Folder, Group, Key, Network, Port, Required, Server, Subnets, Trail

NUMBERS = {
    "ten": 10,
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
NUMBER = rf"\d{{1,5}}|{'|'.join(NUMBERS)}"
PERIOD = rf"({NUMBER})[ -](day|week|month|year)s?\b"
JOINING = "for|of|in|on|to|and|or|with|from|by|at|per|gb|tb|days?|weeks?|months?|years?|hours?|zones?|percent"
SEVERAL = {
    "server": "servers|instances|machines|vms|hosts",
    "database": "databases",
    "shared_folder": "file ?systems|folders|drives",
}
GLACIER = "glacier|cold(?:er)? storage"
ARCHIVED = rf"{GLACIER}|archiv(?:e|es|ed|ing)"
NOT_ABOUT_DELETING = r"(?:(?!delet|remov|expir|kept|keep)[^.;]){0,60}?"
ARCHIVED_AFTER = (
    rf"\b(?:{ARCHIVED})\b{NOT_ABOUT_DELETING}\bafter {PERIOD}",
    rf"\bafter {PERIOD}{NOT_ABOUT_DELETING}\b(?:{ARCHIVED})\b",
)
ALIAS = r"\balias(?:es)?(?:\s+(?:named|called|name|is))?[\s:=]+[\"'`]?(?:alias/)?([a-z0-9][\w/-]*)"
NO_ALIAS = {"for", "to", "so", "that", "and", "which", "on", "with", "in", "it", "as", "is", "or", "of", "the", "a"}
ISOLATED = (
    r"\b(?:isolated|air[- ]?gapped)\b[^.,;]{0,20}\b(?:vpcs?|networks?|subnets?)|"
    r"\b(?:vpcs?|networks?|subnets?)\b[^.,;]{0,20}\b(?:isolated|air[- ]?gapped)\b|\bcut off from the internet\b|"
    r"\b(?:no|without)(?: any| an)? (?:internet (?:access|gateway|connection)|way (?:in|out)\b|"
    r"(?:access|connection|route|way) to the internet)"
)
FROM_ANYWHERE = r"from (?:any|every)where\b|from the (?:whole )?internet\b|from any (?:address|ip)\b"
PORT = r"(?:\b(tcp|udp)\b[^.;,\d]{0,12})?\bports?\s+(\d{1,5})\b(?:\s*/?\s*\(?(tcp|udp)\b)?"
READS_EVERYTHING = (
    r"(?:read|see|view|look at) (?:everything|(?:all|every) resources?\b)|"
    r"read[- ]only (?:access|rights?) to (?:everything|(?:the|our) (?:whole |entire )?account\b)"
)
REPLICA = r"(?:read[- ])?replicas?\b|read(?:[- ]only)? cop(?:y|ies)\b"
RANGE = r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?(?![\d.])"
NEGATED = r"\b(?:no|not|without|never)\b[^.,;]*$|n't\b[^.,;]*$"
NOT_PEOPLE = (
    *("security", "subnet", "log", "target", "parameter", "option", "scaling", "placement", "node", "replication"),
    *("resource", "consumer", "listener", "volume", "instance"),
)
RIGHTS = (
    rf"\ban?\s+((?:(?!{'|'.join(NOT_PEOPLE)})[\w-]+\s+){{0,2}}?)(?:iam\s+)?(group|role)\b"
    r"(?!\s+(?:in|of|model)\b)\s*([^.,;]*)"
)
TRAIL = r"\bcloudtrail\b(?!['\"]?s?\s+(?:logs?|files?|records|events?|buckets?)\b)"
LEAST, MOST_SUBNETS, MOST_ZONES = Subnets(), 6, 3
STORED, PLACED = (Bucket, Trail), (Server, Database, Folder)
NOT_BUILT: tuple[tuple[str, str, tuple[type, ...]], ...] = (
    ("a read replica", REPLICA, (Database,)),
    ("its users", rf"(?:{NUMBER}) (?:users?|members?)\b|with users?\b|users? in it", (Group,)),
    ("a NAT gateway", r"nat\b", (Network,)),
    ("Glacier Deep Archive", r"deep[- ]archive\b", STORED),
    ("a copy in another region", r"cross[- ]region|(?:another|other|second|different) region|replicat", STORED),
    ("a lock on the files", r"object[- ]lock|write[- ]once|worm\b|immutable|legal hold", STORED),
    ("CloudWatch Logs", r"cloudwatch\b", (Trail,)),
    ("a script that installs software", r"install|start-?up script|user[ _-]data|cloud-init", (Server,)),
)


def _number(text: str) -> int:
    return NUMBERS.get(text.lower()) or int(text)


def period(text: str) -> int | None:
    found = re.search(rf"\b{PERIOD}", text, re.IGNORECASE)
    return _number(found[1]) * DAYS[found[2].lower()] if found else None


def how_many(request: str, kind: str) -> int:
    if kind not in SEVERAL:
        return 1
    between = rf"(?:(?!(?:{JOINING})\b)[\w.-]+\s+){{0,3}}?"
    found = re.search(rf"\b({NUMBER})\s+{between}(?:{SEVERAL[kind]})\b", request, re.IGNORECASE)
    return max(1, _number(found[1])) if found else 1


def archived_after(request: str) -> int | None:
    found = (re.search(pattern, request, re.IGNORECASE) for pattern in ARCHIVED_AFTER)
    return next((period(item[0]) for item in found if item), None)


def alias_in(request: str) -> str | None:
    names = (item[1].rstrip("-/_") for item in re.finditer(ALIAS, request, re.IGNORECASE))
    return next((name for name in names if name.lower() not in NO_ALIAS), None)


def _zones(request: str) -> int | None:
    found = re.search(rf"\b({NUMBER})\s+(?:\w+\s+)?(?:zones|azs)\b", request, re.IGNORECASE)
    return _number(found[1]) if found else None


def _counted(request: str, which: str) -> int | None:
    then = rf"(?:subnets?\b|(?:,|and|&|\+)\s*(?:(?:{NUMBER})\s+)?\w+\s+subnets?\b)"
    found = re.search(rf"\b(?:({NUMBER})\s+)?{which}\s*{then}", request, re.IGNORECASE)
    return (_number(found[1]) if found[1] else 0) if found else None


def _asked_subnets(request: str) -> Subnets | None:
    zones, asked = _zones(request), {which: _counted(request, which) for which in ("public", "private")}
    if re.search(r"\bsubnets?\b", request, re.IGNORECASE) is None or (zones is None and not any(asked.values())):
        return None
    each = {which: (zones or 1) if count == 0 else count or 0 for which, count in asked.items()}
    public, private = max(LEAST.public, each["public"]), max(LEAST.private, each["private"])
    if not any(asked.values()) and zones:
        private = max(private, zones)
    return Subnets.model_construct(public=public, private=private, zones=max(LEAST.zones, zones or 0))


def subnets_in(request: str) -> Subnets | None:
    asked = _asked_subnets(request)
    if asked is None or asked == LEAST:
        return None
    return Subnets(
        public=min(asked.public, MOST_SUBNETS),
        private=min(asked.private, MOST_SUBNETS),
        zones=min(asked.zones, MOST_ZONES),
    )


def isolated(request: str) -> bool:
    return re.search(ISOLATED, request, re.IGNORECASE) is not None


def is_replica(text: str) -> bool:
    return re.search(rf"\b(?:{REPLICA})", text.replace("_", " "), re.IGNORECASE) is not None


def rights_in(request: str) -> list[tuple[str, str, str]]:
    found = re.finditer(RIGHTS, request, re.IGNORECASE)
    return [(item[2].lower(), item[1].strip() or item[2].lower(), item[3].strip()) for item in found]


def names_a_trail(request: str) -> bool:
    return re.search(TRAIL, request, re.IGNORECASE) is not None


def _asks(request: str, words: str) -> bool:
    return any(
        not re.search(NEGATED, request[: found.start()], re.IGNORECASE)
        for found in re.finditer(rf"\b(?:{words})", request, re.IGNORECASE)
    )


def from_anywhere(request: str) -> bool:
    return _asks(request, FROM_ANYWHERE)


def port_in(request: str) -> Port | None:
    found = {((it[1] or it[3] or "tcp").lower(), it[2]) for it in re.finditer(PORT, request, re.IGNORECASE)}
    if len(found) != 1:
        return None
    [(protocol, number)] = found
    return Port.model_validate({"protocol": protocol, "number": number}) if 1 <= int(number) <= 65535 else None


def reads_everything(request: str) -> bool:
    return _asks(request, READS_EVERYTHING)


def _public(text: str) -> bool:
    try:
        return not ip_network(text, strict=False).is_private or text.startswith(
            ("192.0.2.", "198.51.100.", "203.0.113.")
        )
    except ValueError:
        return False


def _has(parts: Iterable[Required], kinds: tuple[type, ...]) -> bool:
    return any(isinstance(part, kinds) for part in parts)


def _unmet_numbers(request: str, built: Sequence[Required]) -> list[str]:
    asked = _asked_subnets(request)
    if asked is None or not _has(built, (Network,)):
        return []
    most = ((asked.public, MOST_SUBNETS, "public subnets"), (asked.private, MOST_SUBNETS, "private subnets"))
    return [f"{count} {name}" for count, most, name in (*most, (asked.zones, MOST_ZONES, "zones")) if count > most]


def not_covered(request: str, built: Sequence[Required]) -> list[str]:
    found = [name for name, words, kinds in NOT_BUILT if _has(built, kinds) and _asks(request, words)]
    archived = any(isinstance(part, Bucket) and part.archives_after_days for part in built)
    if _has(built, STORED) and not archived and _asks(request, rf"(?:{GLACIER})\b"):
        found.append("a move to Glacier")
    if _asks(request, r"security groups?\b") and not _has(built, PLACED):
        found.append("a security group of its own")
    if _asks(request, r"cloudtrail\b") and _has(built, (Bucket,)) and not _has(built, (Trail,)):
        found.append("a trail in CloudTrail")
    alias = alias_in(request)
    if alias and not any(isinstance(part, Key) and part.alias == alias for part in built):
        found.append(f"the alias {alias}")
    if isolated(request) and any(isinstance(part, Server) and part.open_to_internet for part in built):
        found.append("a network without the internet")
    ranges = dict.fromkeys(re.findall(RANGE, request))
    return found + _unmet_numbers(request, built) + [f"the address range {item}" for item in ranges if _public(item)]
