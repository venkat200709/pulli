import re
from collections.abc import Iterable
from functools import cached_property
from pathlib import Path

from pulli import hcl
from pulli.provider import Provider

NETWORK = "main"
PLACED_BY = {"vpc_id", "subnet_id", "subnet_ids", "subnets", "vpc_zone_identifier"}


def _called(text: str, base: str, name: str) -> str:
    for block in hcl.blocks(text):
        if len(block.labels) == 2 and re.fullmatch(rf"{base}(?:_\w+)?", block.labels[1]):
            text = hcl.renamed(text, block.labels[0], block.labels[1], name + block.labels[1].removeprefix(base))
    said, instead = base.replace("_", "-"), name.replace("_", "-")[:24].rstrip("-")
    return re.sub(rf'(?<=["/]){re.escape(said)}(?=[-"])', instead, text)


def _in_stack(text: str, stack: list[list[str]]) -> str:
    own = {block.address for block in hcl.blocks(text)}
    labels: dict[str, str] = {}
    for kind, *label in stack:
        labels.setdefault(kind, "".join(label))
    network = labels.get("aws_vpc", NETWORK)
    text = re.sub(rf"\b(aws_vpc|aws_subnet)\.{NETWORK}(?=\b|_)", rf"\g<1>.{network}", text)
    for kind, label in set(re.findall(r"\b(aws_\w+)\.([a-z]\w*)", text)):
        if f"{kind}.{label}" not in own and kind in labels and kind not in {"aws_vpc", "aws_subnet"}:
            text = hcl.renamed(text, kind, label, labels[kind])
    return text


class Examples:
    def __init__(self, home: Path, provider: Provider) -> None:
        self.home, self.provider = home, provider

    @cached_property
    def texts(self) -> dict[str, str]:
        return {path.stem: path.read_text() for path in sorted(self.home.glob("*.tf"))}

    @cached_property
    def _beside(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for kind, text in self.texts.items():
            for block in hcl.blocks(text):
                if block.kind == "resource":
                    found.setdefault(block.labels[0], kind)
        return found

    def _partner(self, kind: str, stack: Iterable[str]) -> str:
        return next((name for name in stack if (self.home / "beside" / name / f"{kind}.tf").exists()), "")

    def _text(self, kind: str) -> str:
        if kind in self.texts:
            return self.texts[kind]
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
