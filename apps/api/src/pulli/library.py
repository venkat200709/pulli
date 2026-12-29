import hashlib
from functools import cached_property
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from pulli import hcl
from pulli.shapes import Frozen


class Benchmark(Frozen):
    title: str
    default: bool
    link: str


class Check(Frozen):
    tool: Literal["checkov", "opa"]
    id: str
    resource: str
    through: str | None = None
    written_in: str | None = None
    line: str | None = None


class Control(Frozen):
    slug: str
    title: str
    summary: str
    when_open: str
    numbers: dict[str, str]
    seen_in: dict[str, tuple[str, ...]]
    applies_to: str
    snippet: str
    checks: tuple[Check, ...] = Field(min_length=1)
    proposed_by: str
    reviewed_by: Literal["Venkatesan", "Neethivendhan"] | None


class NotVisible(Frozen):
    slug: str
    title: str
    why: str
    numbers: dict[str, str]
    applies_to: str


class Library:
    def __init__(self, home: Path) -> None:
        self.home = home
        mapping = yaml.safe_load((home / "mapping.yaml").read_text())
        self.benchmarks = {name: Benchmark(**item) for name, item in mapping["benchmarks"].items()}
        self.controls = {item["slug"]: Control(**item) for item in mapping["controls"]}
        self.not_visible = [NotVisible(**item) for item in mapping["not_visible"]]

    @cached_property
    def default_benchmark(self) -> str:
        return next(name for name, item in self.benchmarks.items() if item.default)

    @cached_property
    def policies(self) -> dict[str, str]:
        return {path.name: path.read_text() for path in sorted((self.home / "policy").glob("*.rego"))}

    @cached_property
    def version(self) -> str:
        parts = [(self.home / "mapping.yaml").read_text(), *self.policies.values()]
        parts += [self.snippet(slug, "logs") for slug in sorted(self.controls)]
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]

    def for_type(self, kind: str, benchmark: str) -> list[Control]:
        return [item for item in self.controls.values() if item.applies_to == kind and benchmark in item.numbers]

    def snippet(self, slug: str, name: str) -> str:
        control = self.controls[slug]
        return self._example(self.home / "fixtures" / slug / control.snippet / "main.tf", name)

    def job_snippet(self, kind: str, name: str) -> str:
        return self._example(self.home / "jobs" / kind / "main.tf", name)

    @staticmethod
    def _example(path: Path, name: str) -> str:
        found = [block.text for block in hcl.blocks(path.read_text()) if block.labels[:1] != ("aws_s3_bucket",)]
        text = "\n\n".join(found)
        return text.replace('" "logs"', f'" "{name}"').replace(".logs.", f".{name}.").replace(".logs]", f".{name}]")
