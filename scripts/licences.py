import json
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from importlib.metadata import PackageNotFoundError, metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "docs/third-party.md"
PARTS = (
    ("Terraform", "BUSL-1.1", "Its extra grant allows this use, because Pulli is not sold"),
    ("AWS provider for Terraform", "MPL-2.0", "Unchanged, in the sandbox"),
    ("Checkov", "Apache-2.0", "Unchanged, in the sandbox, with its own packages"),
    ("Conftest", "Apache-2.0", "Unchanged, in the sandbox"),
    ("AWS Emulator", "CC0-1.0", "As its package says. Unchanged, in the emulator"),
    ("Docker command line", "Apache-2.0", "Unchanged, in the runner"),
    ("PostgreSQL", "PostgreSQL", "Its own image"),
    ("Ollama", "MIT", "Its own image"),
    ("Prometheus, Alertmanager, Jaeger, Caddy", "Apache-2.0", "Their own images, only when they are switched on"),
    ("Qwen2.5-Coder 7B", "Apache-2.0", "Downloaded at the first start"),
    ("all-MiniLM-L6-v2", "Apache-2.0", "The embedding model, in the image of the API"),
    ("Anek Latin, Anek Tamil, Martian Mono", "OFL-1.1", "Fonts of the pages, the comment picture and the PDF report"),
    ("IaC-Eval", "CC-BY-4.0", "20 of its requests, unchanged, in `benchmark/iac-eval.yaml`"),
    ("Numbers of the CIS benchmark", "Not licensed to us", "Only numbers, our own words and a link. No text of CIS"),
)
SPDX = {
    "Apache 2.0": "Apache-2.0",
    "Apache License, Version 2.0": "Apache-2.0",
    "Apache Software License": "Apache-2.0",
    "BSD License": "BSD-3-Clause",
    "ISC License (ISCL)": "ISC",
    "MIT License": "MIT",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
}
KNOWN = {
    *("0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0-1.0", "CNRI-Python", "EPL-2.0"),
    *("GPL-3.0-or-later", "ISC", "LGPL-3.0-only", "LGPL-3.0-or-later", "MIT", "MIT-0", "MPL-2.0", "OFL-1.1", "PSF-2.0"),
}


def _said(command: str, folder: str) -> str:
    return subprocess.run(command.split(), cwd=ROOT / folder, capture_output=True, text=True, check=True).stdout


def _python() -> Iterator[tuple[str, str]]:
    exported = _said("uv export --quiet --locked --no-dev --no-hashes --no-emit-project --no-header", "apps/api")
    for line in exported.splitlines():
        name = re.split(r"[=@ ;\[]", line)[0]
        if not name or name == "#":
            continue
        try:
            about = metadata(name)
        except PackageNotFoundError:
            continue
        named = [item.split(" :: ")[-1] for item in about.get_all("Classifier", []) if item.startswith("License ::")]
        given = named or [str(about.get("License", ""))]
        yield name, about.get("License-Expression") or " AND ".join(SPDX.get(item, item) for item in given)


def _web() -> Iterator[tuple[str, str]]:
    for licence, packages in json.loads(_said("pnpm licenses list --prod --json", "apps/web")).items():
        for package in packages:
            yield package["name"], licence


def _table(packages: Iterable[tuple[str, str]]) -> list[str]:
    under: dict[str, set[str]] = {}
    for name, licence in packages:
        if unknown := set(re.findall(r"[\w.+-]+", licence)) - KNOWN - {"AND", "OR"} or (not licence and {"nothing"}):
            sys.exit(f"{name} says {', '.join(unknown)} about its licence. Read it, then add it to scripts/licences.py")
        under.setdefault(licence, set()).add(name)
    rows = (f"| {licence} | {', '.join(sorted(names))} |" for licence, names in sorted(under.items()))
    return ["| Licence | Packages |", "|---|---|", *rows]


def text() -> str:
    parts = [f"| {name} | {licence} | {how} |" for name, licence, how in PARTS]
    return "\n".join(
        [
            "# Other people's work in Pulli",
            "",
            "Pulli itself is under the [Apache License 2.0](../LICENSE). `scripts/licences.py` writes this list from"
            " the packages that are installed, and stops at a licence that nobody has read yet. `scripts/scan.sh`"
            " lists every part of an image with its version.",
            "",
            "Packages under the LGPL, MPL and EPL are used as they are, and nothing in them was changed.",
            "",
            "## Tools, models, fonts and data",
            "",
            *("| Part | Licence | How |", "|---|---|---|", *parts),
            "",
            "## Python packages",
            "",
            *_table(_python()),
            "",
            "## Packages of the web pages",
            "",
            *_table(_web()),
            "",
        ]
    )


if __name__ == "__main__":
    written = text()
    if "--check" in sys.argv and LIST.read_text() != written:
        sys.exit("docs/third-party.md is out of date. Run scripts/licences.py")
    LIST.write_text(written)
