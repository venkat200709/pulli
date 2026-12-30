from pathlib import Path
from typing import Any, Literal

import yaml

from pulli.benchmark.needs import Need
from pulli.shapes import Frozen


class Case(Frozen):
    id: str
    service: str
    request: str
    needs: tuple[Need, ...] = ()
    rego: str | None = None
    files_for_everyone: bool = False
    group: Literal["new_public", "open_public", "open_own"] = "open_own"


def _read(path: Path) -> Any:
    return yaml.safe_load(path.read_text())


def cases(home: Path) -> tuple[Case, ...]:
    own, known, new = (_read(home / name) for name in ("prompts.yaml", "iac-eval.yaml", "iac-eval-2.yaml"))
    unread = set(new["held_out"])
    public = [
        Case(**item, group="new_public" if item["id"] in unread else "open_public")
        for item in (*new["prompts"], *known["prompts"])
    ]
    return (*public, *(Case(**item, group="open_own") for item in own["prompts"]))
