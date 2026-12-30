import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from pulli import hcl
from pulli.library import Library

DATABASE = "pulli"
VERSIONS = {"postgres": "17.4", "mysql": "8.4.3", "mariadb": "11.4.3"}
COPIES = ("snapshot_identifier", "replicate_source_db", "restore_to_point_in_time", "s3_import")
DECLARED = re.compile(r'^resource "(aws_\w+)"', re.MULTILINE)


@cache
def _tried(home: Path) -> frozenset[str]:
    return frozenset(kind for path in home.glob("*/*.tf") for kind in DECLARED.findall(path.read_text()))


def untried(library: Library, kinds: Iterable[str]) -> list[str]:
    return sorted(set(kinds) - _tried(library.patterns.home))


def _engine(block: hcl.Block) -> str | None:
    return next((name for name in VERSIONS if f'"{name}"' in block.text), None)


def adjusted(code: str) -> tuple[str, tuple[str, ...]]:
    blocks: list[str] = []
    said: list[str] = []
    for block in hcl.blocks(code):
        if block.kind != "resource" or block.labels[0] != "aws_db_instance":
            continue
        if any(hcl.line_of(block, name) for name in COPIES):
            continue
        settings: dict[str, str] = {}
        if not hcl.line_of(block, "db_name"):
            settings["db_name"] = DATABASE
        if (engine := _engine(block)) and not hcl.line_of(block, "engine_version"):
            settings["engine_version"] = VERSIONS[engine]
        if settings:
            lines = "\n".join(f'  {name} = "{value}"' for name, value in settings.items())
            blocks.append(f'resource "aws_db_instance" "{block.labels[1]}" {{\n{lines}\n}}\n')
            names = " and ".join(f"{name} = {value}" for name, value in settings.items())
            said.append(f"{block.address} gets {names}, because the emulator needs them named")
    return "\n".join(blocks), tuple(said)
