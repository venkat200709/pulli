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
    group: Literal["open", "held_out", "iac_eval"] = "open"


def _read(path: Path) -> Any:
    return yaml.safe_load(path.read_text())


def cases(home: Path) -> tuple[Case, ...]:
    own, others = _read(home / "prompts.yaml"), _read(home / "iac-eval.yaml")
    held_out = set(own["held_out"])
    mine = [Case(**item, group="held_out" if item["id"] in held_out else "open") for item in own["prompts"]]
    return (*mine, *(Case(**item, group="iac_eval") for item in others["prompts"]))
