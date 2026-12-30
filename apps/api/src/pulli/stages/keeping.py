import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pulli import hcl
from pulli.library import Library
from pulli.places import squeezed
from pulli.plan import without_index
from pulli.state import RunState

ALSO = {"cidr_block": ("cidr_ipv4",), "ipv6_cidr_block": ("cidr_ipv6",)}


@dataclass(frozen=True)
class Item:
    name: str
    start: int
    end: int
    nested: bool


def _opened(block: str) -> str:
    if "\n" in block:
        return block
    head, body = block[: block.index("{")], block[block.index("{") + 1 : block.rindex("}")]
    return f"{head}{{\n  {body.strip()}\n}}"


def _items(block: str) -> list[Item]:
    inside = block.index("{") + 1
    found = [
        Item(name, block.rfind("\n", 0, start) + 1, end, False) for name, (start, end) in hcl.settings(block).items()
    ]
    for item in hcl.blocks(block[inside : block.rindex("}")]):
        name = item.labels[0] if item.kind == "dynamic" and item.labels else item.kind
        start = inside + item.start
        found.append(Item(name, block.rfind("\n", 0, start) + 1, start + len(item.text), True))
    return sorted(found, key=lambda item: item.start)


def _speaks_of(text: str, keys: Sequence[str]) -> bool:
    if not keys:
        return False
    names = "|".join(re.escape(name) for key in keys for name in (key, *ALSO.get(key, ())))
    return re.search(rf"^[ \t]*\"?(?:{names})s?\"?[ \t]*[={{]", text, re.MULTILINE | re.IGNORECASE) is not None


def _names_one(blocks: Sequence[str], keys: Sequence[str]) -> bool:
    return any(_speaks_of(f"{item.name} =", keys) for block in blocks for item in _items(_opened(block)))


def _replaced(text: str, old: Sequence[tuple[int, int]], new: Sequence[str]) -> str:
    if not old:
        body = text.rstrip().removesuffix("}").rstrip()
        return "\n".join([body, *(f"  {item.strip()}" for item in new), "}"])
    for start, end in reversed(old[1:]):
        text = text[:start].rstrip() + "\n" + text[end:].lstrip("\n")
    start, end = old[0]
    return text[:start] + "\n".join(new) + text[end:]


def merged(mine: str, new: str, keys: Sequence[str], more: bool = False) -> str:
    mine, new = _opened(mine), _opened(new)
    before, after = _items(mine), _items(new)
    names = dict.fromkeys(item.name for item in (*after, *before))
    texts = {
        name: (
            [mine[item.start : item.end] for item in before if item.name == name],
            [new[item.start : item.end] for item in after if item.name == name],
        )
        for name in names
    }
    touched = [name for name, (old, fresh) in texts.items() if any(_speaks_of(text, keys) for text in (*old, *fresh))]
    swapped = any(texts[name][0] and not texts[name][1] for name in touched)
    if swapped or more:
        touched += [name for name, (old, _) in texts.items() if not old and name not in touched]
    for name in touched:
        old, fresh = texts[name]
        pairs = list(zip(old, fresh, strict=False))
        nested = all(item.nested for item in (*before, *after) if item.name == name)
        if nested and len(old) == len(fresh) and not _speaks_of(f"{name} =", keys):
            fresh = [merged(*pair, keys, _names_one(pair, keys)) for pair in pairs]
        places = [(item.start, item.end) for item in _items(mine) if item.name == name]
        mine = _replaced(mine, places, fresh)
    return mine


def _open(library: Library, state: RunState) -> dict[tuple[str, str], tuple[list[str], set[str]]]:
    judged = state.standing.judged
    assert judged is not None
    results = {item.dot: item for item in judged.dots if item.state == "open"}
    found: dict[tuple[str, str], tuple[list[str], set[str]]] = {}
    for dot in state.dots or ():
        if result := results.get(dot.id):
            resource = without_index(dot.resource)
            failing = {without_index(item.resource) for item in result.evidence if item.result != "pass"}
            for check in library.controls[dot.control].checks:
                home = (check.written_in or check.through or "").split(".")[0]
                keys, places = found.setdefault((resource, home), ([], set()))
                keys += [check.line] if check.line else []
                places |= failing | {resource}
    return found


def _faulty(block: hcl.Block, lines: Iterable[int]) -> list[str]:
    inside = [sum(map(len, block.text.splitlines(True)[: line - block.line])) for line in lines]
    ends = [(item, block.text.find("\n", item.end)) for item in _items(block.text)]
    return [item.name for item, end in ends if any(item.start <= at <= max(item.end, end) for at in inside)]


def _accepted(library: Library, state: RunState, answer: str, theirs: set[str], blocks: dict[str, hcl.Block]) -> str:
    keys: dict[str, list[str]] = {}
    beside: set[str] = set()
    for (resource, home), (names, places) in _open(library, state).items():
        for address, block in blocks.items():
            if home:
                if block.labels[:1] == (home,) and (address in places or hcl.mentions(block, resource)):
                    beside.add(address)
            elif address in places:
                keys.setdefault(address, []).extend(names)
    documents = [block.address for block in blocks.values() if block.kind == "data"]
    for document in documents:
        for address in [address for address in keys if hcl.mentions(blocks[address], document)]:
            keys.setdefault(document, []).extend(keys[address])
        if any(hcl.mentions(blocks[address], document) for address in beside):
            beside.add(document)
    changes: list[str] = []
    for block in hcl.blocks(answer):
        mine = blocks.get(block.address)
        if mine is None or block.address not in theirs or block.address in beside:
            changes.append(block.text)
        elif block.address in keys:
            text = merged(mine.text, block.text, keys[block.address])
            if squeezed(text) != squeezed(mine.text):
                changes.append(text)
    return "\n\n".join(changes)


def kept(library: Library, state: RunState, answer: str) -> str:
    standing = state.standing
    if state.given is None or standing.code is None:
        return answer
    theirs = {block.address for block in hcl.blocks(state.given.code)}
    blocks = {block.address: block for block in hcl.blocks(standing.code)}
    if standing.judged is not None:
        return _accepted(library, state, answer, theirs, blocks)
    lines = [item.line for item in standing.problems if item.line]
    changes: list[str] = []
    for block in hcl.blocks(answer):
        mine = blocks.get(block.address) if block.address in theirs else None
        if mine:
            names = _faulty(mine, [line for line in lines if mine.line < line <= mine.last_line])
            changes.append(merged(mine.text, block.text, names, more=True))
        else:
            changes.append(block.text)
    return "\n\n".join(changes)
