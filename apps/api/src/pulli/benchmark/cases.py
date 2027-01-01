from pathlib import Path
from typing import Any, Literal

import yaml

from pulli.benchmark.needs import Need
from pulli.shapes import Frozen

FILES = ("prompts.yaml", "iac-eval.yaml", "iac-eval-2.yaml", "iac-eval-3.yaml", "iac-eval-4.yaml", "iac-eval-5.yaml")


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
    own, first, second, third, fourth, new = (_read(home / name)["prompts"] for name in FILES)
    return (
        *(Case(**item, group="new_public") for item in new),
        *(Case(**item, group="open_public") for item in (*fourth, *third, *second, *first)),
        *(Case(**item, group="open_own") for item in own),
    )
