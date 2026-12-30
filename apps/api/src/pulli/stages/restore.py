from collections.abc import Iterator

from pulli import hcl
from pulli.library import Library
from pulli.places import squeezed
from pulli.plan import without_index
from pulli.state import Round, RunState


def broken_blocks(standing: Round) -> list[hcl.Block]:
    code = standing.code or ""
    named = {
        (item.block or "").replace('"', "").removeprefix("resource ").replace(" ", ".") for item in standing.problems
    }
    lines = [item.line for item in standing.problems if item.line and not item.block]
    return [
        block
        for block in hcl.blocks(code)
        if block.address in named or any(block.line <= line <= block.last_line for line in lines)
    ]


def _wrong(state: RunState) -> set[str]:
    judged = state.standing.judged
    if judged is None:
        return {block.address for block in broken_blocks(state.standing)}
    resources = {dot.id: dot.resource for dot in state.dots or ()}
    found = {without_index(loss.resource) for loss in judged.losses}
    for result in judged.dots:
        if result.state == "open":
            found.add(without_index(resources[result.dot]))
            found |= {without_index(item.resource) for item in result.evidence if item.result != "pass"}
    return found


def _ways(state: RunState, tested: str) -> Iterator[str]:
    code, wrong = state.standing.code or "", _wrong(state)
    known = {block.address: block for block in hcl.blocks(tested)}
    mine = hcl.blocks(code)
    if wrong:
        near = wrong | {name for name, block in known.items() if any(hcl.mentions(block, item) for item in wrong)}
        near |= known.keys() - {block.address for block in mine}
        kept = [block.text for block in mine if block.address not in wrong or block.address in known]
        changes = [block.text for name, block in known.items() if name in near]
        yield hcl.splice("\n\n".join(kept), "\n\n".join(changes))
    yield tested


def restored(library: Library, state: RunState) -> str | None:
    if state.given is not None or state.intent is None or not state.intent.resources:
        return None
    tried = {squeezed(item.code) for item in state.rounds if item.code}
    ways = _ways(state, library.patterns.stack(state.intent))
    return next((code for code in ways if squeezed(code) not in tried), None)


def put_back(before: str, after: str) -> str:
    known = {block.address: squeezed(block.text) for block in hcl.blocks(before)}
    return "\n\n".join(block.text for block in hcl.blocks(after) if known.get(block.address) != squeezed(block.text))
