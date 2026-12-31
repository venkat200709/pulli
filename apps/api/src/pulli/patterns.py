import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from string import ascii_lowercase

from pulli import hcl
from pulli.intent import (
    ArchivesAfter,
    Bucket,
    Database,
    Duty,
    ExpiresAfter,
    ExpiresEverything,
    Group,
    HasAlias,
    HasSubnets,
    IntentSpec,
    Job,
    Key,
    Network,
    OpensTo,
    Port,
    ReachedByServers,
    ReachedFromNetwork,
    ReachesStorage,
    Required,
    Role,
    Sensitivity,
    ServesWeb,
    SharedWith,
    StoresFiles,
)
from pulli.shapes import Frozen

NETWORK, SERVER, FILES = "main", "web", "files"
REGION = "us-east-1"
PREFIX = 24
LIFECYCLE = "aws_s3_bucket_lifecycle_configuration"
WAYS_OUT = {"aws_internet_gateway", "aws_route_table", "aws_route_table_association"}


class Pattern(Frozen):
    title: str
    text: str


@cache
def _read(path: Path) -> str:
    return path.read_text() if path.exists() else ""


def _named(text: str, names: dict[str, str]) -> str:
    def label(found: str) -> str:
        return "_".join(names.get(part, part) for part in found.split("_"))

    def replaced(found: re.Match[str]) -> str:
        if found["declared"]:
            return f'"{found["declared"]}" "{label(found["label"])}"'
        if found["kind"]:
            return f"{found['kind']}.{label(found['name'])}"
        return names[found["word"]].replace("_", "-")[:PREFIX].rstrip("-")

    words = "|".join(map(re.escape, names))
    return re.sub(
        r'"(?P<declared>aws_\w+)" "(?P<label>\w+)"'
        r"|\b(?P<kind>aws_\w+)\.(?P<name>\w+)"
        rf'|(?<=["/])(?P<word>{words})(?=[-/"])',
        replaced,
        text,
    )


def _filled(text: str, job: Job | Database | Key) -> str:
    match job:
        case ExpiresAfter(days=days) | ExpiresEverything(days=days):
            return text.replace("days = 30", f"days = {days}")
        case ArchivesAfter(days=days):
            return re.sub(r"(days\s*= )30", rf"\g<1>{days}", text)
        case HasAlias(alias=alias):
            return text.replace('"alias/example"', f'"alias/{alias}"')
        case ReachedByServers(port=port) | ReachedFromNetwork(port=port):
            return re.sub(r"(_port\s*= )\d+", rf"\g<1>{port}", text)
        case SharedWith(accounts=accounts) | OpensTo(accounts=accounts):
            named = ", ".join(f'"arn:aws:iam::{account}:root"' for account in accounts)
            return text.replace('"arn:aws:iam::111122223333:root"', named)
        case ServesWeb(port=Port(protocol=protocol, number=number) as port):
            text = re.sub(r"(_port\s*= )\d+", rf"\g<1>{number}", text).replace('_https"', f'_{protocol}"')
            text = text.replace("HTTPS from the internet", f"{port} from the internet")
            return re.sub(r'(ip_protocol\s*= )"tcp"', rf'\g<1>"{protocol}"', text)
        case Database(engine=engine):
            return text.replace('"postgres"', f'"{engine}"')
        case Key(name=name):
            return text.replace('"Key for signing"', f'"Key for {name.replace("_", " ")}"')
        case _:
            return text


def _on_bucket(text: str, address: str) -> str:
    text = re.sub(r'"arn:aws:s3:::[\w-]+/\*"', f'"${{{address}.arn}}/*"', text)
    return re.sub(r'"arn:aws:s3:::[\w-]+"', f"{address}.arn", text)


def _numbered(text: str, at: int, zones: int) -> str:
    text = re.sub(r"_b\b", f"_{ascii_lowercase[at]}", text)
    text = re.sub(r"\b(10\.20\.\d?)1\.0/24", rf"\g<1>{at}.0/24", text)
    return text.replace("names[1]", f"names[{at % zones}]")


def _without_ways_out(text: str) -> str:
    return hcl.without(
        text,
        [
            block
            for block in hcl.blocks(text)
            if block.labels[0] in WAYS_OUT or (block.labels[0] == "aws_subnet" and block.labels[1].endswith("_public"))
        ],
    )


def _together(items: Iterable[Pattern]) -> list[Pattern]:
    kept: list[Pattern] = []
    rules: int | None = None
    for item in items:
        if f'"{LIFECYCLE}"' not in item.text:
            kept.append(item)
        elif rules is None:
            rules = len(kept)
            kept.append(item)
        else:
            first, more = kept[rules], item.text[item.text.index("  rule {") :]
            title = f"{first.title} and {item.title.removeprefix('To ')}"
            kept[rules] = Pattern(title=title, text=f"{first.text.rstrip().removesuffix('}').rstrip()}\n\n{more}")
    return kept


def _first_bucket(intent: IntentSpec) -> Bucket | None:
    return next((item for item in intent.resources if isinstance(item, Bucket)), None)


class Patterns:
    def __init__(self, home: Path) -> None:
        self.home = home

    def _rendered(self, intent: IntentSpec, address: str, file: str, servers: Iterable[str] = ("",)) -> str:
        kind, name = address.split(".")
        part = _read(self.home / kind / "part.tf")
        example = next(block.labels[1] for block in hcl.blocks(part) if block.labels[0] == kind)
        text = _read(self.home / kind / f"{file}.tf")
        return "\n\n".join(
            _named(text, {NETWORK: intent.network, SERVER: server or SERVER, example: name}).strip()
            for server in servers
        )

    def _stores(self, intent: IntentSpec, address: str, bucket: str) -> str:
        kept = next(item for item in intent.storage if item.name == bucket)
        file = "stores_files_with_key" if intent.has_own_key(kept) else "stores_files"
        kind, name = address.split(".")
        return _named(_read(self.home / kind / f"{file}.tf"), {SERVER: name, FILES: bucket}).strip()

    def _subnets(self, intent: IntentSpec, address: str, job: HasSubnets) -> str:
        have = {"public": 1, "private": 2}
        return "\n\n".join(
            _numbered(self._rendered(intent, address, f"{which}_subnet"), at, job.zones)
            for which, count in (("public", job.public), ("private", job.private))
            for at in range(have[which], count)
        )

    def _endpoint(self, intent: IntentSpec, part: Required, duty: Duty) -> str:
        text = self._rendered(intent, duty.address, duty.job.kind).replace(f".{REGION}.", f".{intent.region}.")
        alone = isinstance(part, Network) and intent.is_isolated(part)
        return text.replace(f", aws_route_table.{intent.network}_public.id", "") if alone else text

    def _duty(self, intent: IntentSpec, part: Required, duty: Duty) -> str:
        if isinstance(duty.job, StoresFiles):
            return "\n\n".join(self._stores(intent, duty.address, bucket) for bucket in duty.job.buckets)
        if isinstance(duty.job, ReachesStorage):
            return self._endpoint(intent, part, duty)
        if isinstance(duty.job, HasSubnets):
            return self._subnets(intent, duty.address, duty.job)
        servers = duty.job.servers if isinstance(duty.job, ReachedByServers) else ("",)
        text = _filled(self._rendered(intent, duty.address, duty.job.kind, servers), duty.job)
        return _filled(text, part) if isinstance(part, Database | Key) else text

    def _rights(self, intent: IntentSpec, part: Role | Group) -> str:
        text = self._rendered(intent, part.address, "part")
        if isinstance(part, Role) and part.used_by:
            named = [f'"arn:aws:iam::{account}:root"' for account in part.used_by]
            trusted = named[0] if len(named) == 1 else f"[{', '.join(named)}]"
            text = text.replace('Service = "ec2.amazonaws.com"', f"AWS = {trusted}")
        elif isinstance(part, Role) and part.service:
            text = text.replace('Service = "ec2.amazonaws.com"', f'Service = "{part.service}"')
        if part.reads_everything:
            first = next(block for block in hcl.blocks(text) if block.address == part.address)
            return f"{first.text}\n\n{self._rendered(intent, part.address, 'reads_everything')}"
        bucket = _first_bucket(intent)
        return _on_bucket(text, bucket.address) if bucket else text

    def _part(self, intent: IntentSpec, part: Required) -> str:
        if isinstance(part, Role | Group):
            return self._rights(intent, part)
        text = self._rendered(intent, part.address, "part")
        if isinstance(part, Network) and intent.is_isolated(part):
            return _without_ways_out(text)
        return _filled(text, part) if isinstance(part, Database | Key) else text

    def _key_of_bucket(self, intent: IntentSpec, part: Required) -> list[Pattern]:
        bucket = _first_bucket(intent)
        if not isinstance(part, Role | Group) or not bucket or not intent.has_own_key(bucket):
            return []
        text = self._rendered(intent, part.address, "opens_key", (bucket.name,))
        return [Pattern(title=f"To use the key of {bucket.address}", text=text)]

    def of(self, intent: IntentSpec, part: Required) -> tuple[Pattern, ...]:
        duties = _together(
            Pattern(title=f"To {duty.job}", text=text)
            for duty in intent.duties(part)
            if (text := self._duty(intent, part, duty))
        )
        duties += self._key_of_bucket(intent, part)
        replaced = {block.address for item in duties for block in hcl.blocks(item.text)}
        text = self._part(intent, part)
        kept = hcl.without(text, [block for block in hcl.blocks(text) if block.address in replaced])
        return (Pattern(title=f"For {part.address}", text=kept.strip()), *duties)

    def addresses(self, intent: IntentSpec, part: Required) -> tuple[str, ...]:
        found = [block for item in self.of(intent, part) for block in hcl.blocks(item.text)]
        return tuple(dict.fromkeys([part.address, *(block.address for block in found)]))

    def example(self, intent: IntentSpec, part: Required) -> str:
        code = ""
        for item in self.of(intent, part):
            code = hcl.splice(code, item.text)
        return code

    def network(self) -> str:
        part = Network(name=NETWORK, purpose="connects the rest of this stack")
        intent = IntentSpec(title="network", resources=(part,), sensitivity=Sensitivity.INTERNAL, region=REGION)
        return self.example(intent, part)

    def database(self, name: str, network: str) -> str:
        part = Database(name=name, purpose="keeps the data of this stack")
        apart = f"{network}_net" if name == network else network
        around = Network(name=apart, purpose="connects the rest of this stack")
        intent = IntentSpec(title="database", resources=(around, part), sensitivity=Sensitivity.INTERNAL, region=REGION)
        return re.sub(rf"\b(aws_vpc|aws_subnet)\.{apart}(?=[._])", rf"\1.{network}", self.example(intent, part))

    def stack(self, intent: IntentSpec) -> str:
        code = ""
        for part in intent.resources:
            code = hcl.splice(code, self.example(intent, part))
        return code
