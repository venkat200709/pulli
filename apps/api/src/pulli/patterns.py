import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from pulli import hcl
from pulli.intent import (
    Bucket,
    Database,
    Duty,
    ExpiresAfter,
    ExpiresEverything,
    Group,
    IntentSpec,
    Job,
    ReachedByServers,
    ReachedFromNetwork,
    ReachesStorage,
    Required,
    Role,
    SharedWith,
    StoresFiles,
)
from pulli.shapes import Frozen

NETWORK, SERVER, FILES = "main", "web", "files"
REGION = "us-east-1"
PREFIX = 24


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


def _filled(text: str, job: Job | Database) -> str:
    match job:
        case ExpiresAfter(days=days) | ExpiresEverything(days=days):
            return text.replace("days = 30", f"days = {days}")
        case ReachedByServers(port=port) | ReachedFromNetwork(port=port):
            return re.sub(r"(_port\s*= )\d+", rf"\g<1>{port}", text)
        case SharedWith(accounts=accounts):
            named = ", ".join(f'"arn:aws:iam::{account}:root"' for account in accounts)
            return text.replace('"arn:aws:iam::111122223333:root"', named)
        case Database(engine=engine):
            return text.replace('"postgres"', f'"{engine}"')
        case _:
            return text


def _on_bucket(text: str, address: str) -> str:
    text = re.sub(r'"arn:aws:s3:::[\w-]+/\*"', f'"${{{address}.arn}}/*"', text)
    return re.sub(r'"arn:aws:s3:::[\w-]+"', f"{address}.arn", text)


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

    def _duty(self, intent: IntentSpec, part: Required, duty: Duty) -> str:
        if isinstance(duty.job, StoresFiles):
            return "\n\n".join(self._stores(intent, duty.address, bucket) for bucket in duty.job.buckets)
        if isinstance(duty.job, ReachesStorage):
            return self._rendered(intent, duty.address, duty.job.kind).replace(f".{REGION}.", f".{intent.region}.")
        servers = duty.job.servers if isinstance(duty.job, ReachedByServers) else ("",)
        text = _filled(self._rendered(intent, duty.address, duty.job.kind, servers), duty.job)
        return _filled(text, part) if isinstance(part, Database) else text

    def _part(self, intent: IntentSpec, part: Required) -> str:
        text = self._rendered(intent, part.address, "part")
        bucket = _first_bucket(intent)
        if isinstance(part, Role | Group) and bucket:
            return _on_bucket(text, bucket.address)
        return _filled(text, part) if isinstance(part, Database) else text

    def _key_of_bucket(self, intent: IntentSpec, part: Required) -> list[Pattern]:
        bucket = _first_bucket(intent)
        if not isinstance(part, Role | Group) or not bucket or not intent.has_own_key(bucket):
            return []
        text = self._rendered(intent, part.address, "opens_key", (bucket.name,))
        return [Pattern(title=f"To use the key of {bucket.address}", text=text)]

    def of(self, intent: IntentSpec, part: Required) -> tuple[Pattern, ...]:
        duties = [
            Pattern(title=f"To {duty.job}", text=text)
            for duty in intent.duties(part)
            if (text := self._duty(intent, part, duty))
        ]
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

    def stack(self, intent: IntentSpec) -> str:
        code = ""
        for part in intent.resources:
            code = hcl.splice(code, self.example(intent, part))
        return code
