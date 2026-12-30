from collections.abc import Iterable
from typing import Any

from fastapi import FastAPI
from fastapi.routing import RouteContext, iter_route_contexts

from pulli.accounts.roles import RIGHTS
from pulli.api.access import Needs, Tries, anyone

DESCRIPTION = "/api/openapi.json"
GROUPS = {
    "runs": "Runs",
    "stacks": "Saved stacks",
    "watches": "Watches on the emulator",
    "exceptions": "Exceptions",
    "shared": "Links that show one run",
    "recorded": "Recorded runs",
    "workspace": "The workspace",
    "me": "Your account",
    "sign-in": "Sign-in",
    "sign-out": "Sign-out",
    "library": "Controls",
    "benchmarks": "Benchmark",
    "github": "GitHub",
    "status": "Status",
    "health": "Health",
    "live": "Health check of the container",
}
FIRST = """# The API

This page is written from the code by `python -m pulli.api.export`. [`openapi.json`](../apps/api/openapi.json) holds \
every field of every answer.

- Everything is JSON. A refusal has a `message` and a `next_step`, both in plain words.
- A run answers at once with its ID and goes on by itself. Follow it with its `stream`, which sends every event since \
the one named in `Last-Event-ID`.
- With sign-in, a call needs the cookie of a signed-in person. **Who** names the roles that may make it.
- A public demo also lets visitors without an account start a few runs a day, and read their own.
- A page of another website cannot call it, and nobody gets more than 600 answers in a minute.
"""


def allowed(route: RouteContext) -> set[str]:
    found: set[str] = set()
    waiting = [route.dependant]
    while waiting:
        item = waiting.pop()
        if isinstance(item.call, Needs | Tries):
            found.add(item.call.right)
        elif item.call is anyone:
            found.add("anyone")
        waiting += item.dependencies
    return found


def _who(rights: set[str]) -> str:
    if "anyone" in rights:
        return "Anybody"
    if rights == {"read"}:
        return "Every member"
    return ", ".join(role.title() for role, may in RIGHTS.items() if rights <= may)


def _type(schema: dict[str, Any]) -> str:
    if "enum" in schema:
        return " or ".join(f"`{item}`" for item in schema["enum"])
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return " or ".join(_type(item) for item in schema["anyOf"] if item.get("type") != "null")
    if schema.get("type") == "array":
        return f"list of {_type(schema['items'])}"
    return {"string": "text", "integer": "number", "boolean": "yes or no"}.get(schema.get("type", ""), "object")


def _fields(call: dict[str, Any], schemas: dict[str, Any]) -> str:
    asked = [
        (item["name"], item["schema"], item["required"])
        for item in call.get("parameters", [])
        if item["in"] != "path" or "enum" in item["schema"]
    ]
    for body in call.get("requestBody", {}).get("content", {}).values():
        shape = schemas[body["schema"]["$ref"].rsplit("/", 1)[-1]]
        asked += [(name, field, name in shape.get("required", ())) for name, field in shape["properties"].items()]
    said = (f"`{name}`: {_type(schema)}{'' if required else ', optional'}" for name, schema, required in asked)
    return "<br>".join(said)


def _table(calls: Iterable[tuple[str, str, dict[str, Any], str]], schemas: dict[str, Any]) -> list[str]:
    rows = (
        f"| `{method} {path}` | {call['summary'].capitalize()} | {who} | {_fields(call, schemas)} |"
        for method, path, call, who in calls
    )
    return ["| Call | What | Who | Takes |", "|---|---|---|---|", *rows, ""]


def pages(app: FastAPI) -> str:
    said, groups = app.openapi(), {name: [] for name in GROUPS}
    for route in iter_route_contexts(app.routes):
        path = route.path or ""
        if path != DESCRIPTION:
            for method in route.methods or ():
                call = said["paths"][path][method.lower()]
                groups[path.split("/")[2]].append((method, path, call, _who(allowed(route))))
    lines = [FIRST]
    for name, calls in groups.items():
        lines += [f"## {GROUPS[name]}", "", *_table(calls, said["components"]["schemas"])]
    return "\n".join(lines)
