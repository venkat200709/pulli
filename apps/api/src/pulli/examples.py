import re
from collections.abc import Iterable
from functools import cached_property
from pathlib import Path

from pulli import hcl, ranges
from pulli.provider import Provider

NETWORK, SECOND, VPC = "main", "second", "aws_vpc"
NO_HYPHENS = {
    "aws_athena_database",
    "aws_glue_catalog_database",
    "aws_glue_catalog_table",
    "aws_iot_topic_rule",
    "aws_keyspaces_keyspace",
    "aws_keyspaces_table",
}
PLAIN_NAME = r'(?m)^( +(?:name|table_name) +=|  (?:name|table_name) =) "([^"$]+)"'
SHORT_NAMES = {"aws_lb", "aws_lb_target_group"}
LONG_PREFIX = r'(name_prefix\s*= "[^"]{1,4}[^"-])[^"]+"'
PATTERNS = ("aws_efs_file_system", "aws_kms_key", "aws_s3_bucket", "aws_vpc")
PLACED_BY = {"vpc_id", "subnet_id", "subnet_ids", "subnets", "vpc_zone_identifier"}


def _called(text: str, base: str, name: str) -> str:
    for block in sorted(hcl.blocks(text), key=lambda it: -len(it.labels[-1]) if it.labels else 0):
        if len(block.labels) == 2 and re.fullmatch(rf"{base}(?:_\w+)?", block.labels[1]):
            text = hcl.renamed(text, block.labels[0], block.labels[1], name + block.labels[1].removeprefix(base))
    said, instead = base.replace("_", "-"), name.replace("_", "-")[:24].rstrip("-")
    text = re.sub(rf'(?<=["/]){re.escape(said)}(?=[-"])', instead, text)
    text = re.sub(r'(\bdatabase_name\s*= )"([^"]+)"', lambda it: f'{it[1]}"{it[2].replace("-", "_")}"', text)
    for block in reversed(hcl.blocks(text)):
        if block.labels[:1] and block.labels[0] in SHORT_NAMES:
            text = text[: block.start] + re.sub(LONG_PREFIX, r'\1-"', block.text) + text[block.end :]
        if block.labels[:1] and block.labels[0] in NO_HYPHENS:
            own = re.sub(PLAIN_NAME, lambda it: f'{it[1]} "{it[2].replace("-", "_")}"', block.text)
            text = text[: block.start] + own + text[block.end :]
    return text


def _in_its_own_range(text: str, others: int) -> str:
    before, after = ranges.network("10.20.0.0/16"), ranges.network(f"10.{20 + 10 * others}.0.0/16")
    return ranges.moved(text, before, after) if before and after and others else text


def _in_stack(text: str, stack: list[list[str]]) -> str:
    own = {block.address for block in hcl.blocks(text)}
    labels: dict[str, str] = {}
    for kind, *label in stack:
        labels.setdefault(kind, "".join(label))
    network = labels.get("aws_vpc", NETWORK)
    text = re.sub(rf"\b(aws_vpc|aws_subnet)\.{NETWORK}(?=\b|_)", rf"\g<1>.{network}", text)
    for kind in {kind for kind in re.findall(rf"\b(aws_\w+)\.{SECOND}\b", text) if f"{kind}.{SECOND}" not in own}:
        beside = list(dict.fromkeys("".join(label) for other, *label in stack if other == kind))
        text = hcl.renamed(text, kind, SECOND, beside[1]) if len(beside) > 1 else text
    for kind, label in set(re.findall(r"\b(aws_\w+)\.([a-z]\w*)", text)):
        if f"{kind}.{label}" not in own and kind in labels and kind not in {VPC, "aws_subnet"} and label != SECOND:
            text = hcl.renamed(text, kind, label, labels[kind])
    return text


class Examples:
    def __init__(self, home: Path, provider: Provider) -> None:
        self.home, self.patterns, self.provider = home / "extras", home / "patterns", provider

    @cached_property
    def texts(self) -> dict[str, str]:
        return {path.stem: path.read_text() for path in sorted(self.home.glob("*.tf"))}

    @cached_property
    def lookups(self) -> dict[str, hcl.Block]:
        found = (block for text in self.texts.values() for block in hcl.blocks(text) if block.kind == "data")
        return {block.labels[0]: block for block in found}

    @cached_property
    def _beside(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for kind, text in self.texts.items():
            for block in hcl.blocks(text):
                if block.kind == "resource":
                    found.setdefault(block.labels[0], kind)
        return found

    def home_of(self, kind: str) -> str | None:
        return kind if kind in self.texts else self._beside.get(kind)

    def label_in(self, home: str) -> str:
        return next(block.labels[1] for block in hcl.blocks(self.texts[home]) if block.labels[:1] == (home,))

    def _partner(self, kind: str, stack: Iterable[str]) -> str:
        return next((name for name in stack if (self.home / "beside" / name / f"{kind}.tf").exists()), "")

    def _text(self, kind: str) -> str:
        if kind in self.texts:
            return self.texts[kind]
        if kind in PATTERNS:
            return (self.patterns / kind / "part.tf").read_text()
        blocks = hcl.blocks(self.texts.get(self._beside.get(kind, ""), ""))
        return "\n\n".join(block.text for block in blocks if block.labels[:1] == (kind,))

    def of(self, kind: str, name: str, stack: Iterable[str] = ()) -> str:
        have = [address.split(".", 1) for address in stack]
        labels = {item[0]: item[1] for item in reversed(have) if len(item) == 2}
        partner = self._partner(kind, labels)
        text = (self.home / "beside" / partner / f"{kind}.tf").read_text() if partner else self._text(kind)
        base = next((block.labels[1] for block in hcl.blocks(text) if block.labels[:1] == (kind,)), None)
        if base is None:
            return ""
        text = _called(text, base, name)
        if kind == VPC:
            text = _in_its_own_range(text, sum(item[0] == VPC for item in have))
        if partner:
            theirs = next(block.labels[1] for block in hcl.blocks(text) if block.labels[:1] == (partner,))
            text = hcl.renamed(text, partner, theirs, labels[partner])
        return _in_stack(text, have).strip()

    def _placed(self, kind: str) -> bool:
        if text := self._text(kind):
            return "aws_vpc." in text or "aws_subnet." in text
        shape = self.provider.kinds.get(kind, {})
        return any(isinstance(item, str) and item.startswith("!") for name, item in shape.items() if name in PLACED_BY)

    def need_a_network(self, kinds: Iterable[str]) -> bool:
        return any(map(self._placed, kinds))
