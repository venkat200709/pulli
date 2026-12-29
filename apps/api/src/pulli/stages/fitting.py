import re
from collections.abc import Iterable, Sequence

from pulli import hcl
from pulli.library import Control

MANY = ("for_each", "count")


def _value(text: str, name: str) -> str | None:
    found = hcl.settings(text).get(name)
    return text[found[0] : found[1]].strip() if found else None


def own_settings(control: Control, pattern: str, address: str) -> dict[str, str] | None:
    blocks = hcl.blocks(pattern)
    if [block.address for block in blocks] != [address]:
        return None
    names = {check.line for check in control.checks if check.line}
    found = {name: value for name in names if (value := _value(blocks[0].text, name))}
    return found if found and len(found) == len(names) else None


def corrected(text: str, changes: Iterable[dict[str, str]]) -> str:
    for change in changes:
        for name, value in change.items():
            text = hcl.with_setting(text, name, value)
    return text


def _named_as_there(pattern: str, near: Sequence[hcl.Block], address: str) -> str:
    for block in hcl.blocks(pattern):
        if block.kind != "resource" or block.address == address:
            continue
        kind, label = block.labels
        theirs = [item.labels[1] for item in near if item.kind == "resource" and item.labels[0] == kind]
        if len(theirs) == 1:
            pattern = hcl.renamed(pattern, kind, label, theirs[0])
    return pattern


def _once_for_each(pattern: str, near: Sequence[hcl.Block], address: str) -> str:
    owner = next((block for block in near if block.address == address), None)
    many = next((name for name in MANY if owner and _value(owner.text, name)), None)
    if many is None:
        return pattern
    one = "each.value." if many == "for_each" else f"{address}[count.index]."
    repeated = f"  {many} = {address if many == 'for_each' else f'length({address})'}\n"
    text = pattern
    for block in reversed(hcl.blocks(pattern)):
        if block.address == address or not hcl.mentions(block, address):
            continue
        head, body = block.text.split("\n", 1)
        body = re.sub(rf"(?<![\w.]){re.escape(address)}\.", one, body)
        text = text[: block.start] + f"{head}\n{repeated}{body}" + text[block.end :]
    return text


def fitted(pattern: str, near: Sequence[hcl.Block], address: str) -> str:
    return _once_for_each(_named_as_there(pattern, near, address), near, address)
