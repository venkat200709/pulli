import re
from collections.abc import Iterator
from typing import Any

Plan = dict[str, Any]
Resource = dict[str, Any]


def _walk(module: dict[str, Any]) -> Iterator[Resource]:
    yield from module.get("resources", [])
    for child in module.get("child_modules", []):
        yield from _walk(child)


def without_index(address: str) -> str:
    return re.sub(r"\[[^\]]*\]", "", address)


def managed(plan: Plan) -> list[Resource]:
    return [item for item in _walk(plan["planned_values"]["root_module"]) if item["mode"] == "managed"]


def written(plan: Plan) -> dict[str, dict[str, Any]]:
    module = plan["configuration"]["root_module"]
    return {item["address"]: item.get("expressions", {}) for item in module.get("resources", [])}


def attached(plan: Plan, kind: str, through: str, target: str) -> list[Resource]:
    planned = managed(plan)
    names = {item["address"]: item["values"].get("bucket") for item in planned if item["type"] == "aws_s3_bucket"}
    expressions = written(plan)
    found: list[Resource] = []
    for item in planned:
        if item["type"] != kind:
            continue
        references = expressions.get(without_index(item["address"]), {}).get(through, {}).get("references", [])
        literal = item["values"].get(through)
        if target in references or (literal is not None and literal == names.get(target)):
            found.append(item)
    return found


def first(value: Any) -> dict[str, Any]:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return {}
