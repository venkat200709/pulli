import json
import logging
import os
import re
from collections.abc import Iterator
from importlib.resources import files

import pytest
import yaml
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from pulli import telemetry
from pulli.library import Library
from pulli.masking import masked
from pulli.models.base import Prompt
from pulli.models.ollama import OPTIONS, Ollama
from pulli.models.openai import OpenAICompatible
from pulli.sandbox import LIMITS, docker
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from tests.conftest import ROOT
from tests.fakes import ACCESS, KMS, TLS, Bench, block, fenced

COMMIT = re.compile(r"@[0-9a-f]{40}$")
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
OWN_IMAGE = re.compile(r"^\$\{PULLI_[A-Z]+_IMAGE:-pulli/[a-z]+:local\}$")
QUESTION = Prompt(name="generate", version="1", system="You write Terraform", user="A bucket")
WAYS_OUT = """
import os, pathlib, socket
ways = {
    "network": lambda: socket.create_connection(("1.1.1.1", 443), 2),
    "names": lambda: socket.getaddrinfo("example.com", 443),
    "disk": lambda: pathlib.Path("/usr/left-behind").write_text(""),
    "root": lambda: os.setuid(0),
    "docker": lambda: pathlib.Path("/var/run/docker.sock").stat(),
}
for name, way in ways.items():
    try:
        way()
        print(name)
    except OSError:
        pass
print("tried")
"""
PROMPTS = sorted(path.name for path in files("pulli.prompts").iterdir() if path.name.endswith(".md"))


def _values(given: object, name: str) -> Iterator[str]:
    if isinstance(given, dict):
        for key, value in given.items():
            if key == name and isinstance(value, str):
                yield value
            yield from _values(value, name)
    elif isinstance(given, list):
        for value in given:
            yield from _values(value, name)


def test_every_action_is_pinned_to_a_commit() -> None:
    paths = [*(ROOT / ".github/workflows").glob("*.yml"), ROOT / "action.yml", ROOT / "comment/action.yml"]
    used = [item for path in paths for item in _values(yaml.safe_load(path.read_text()), "uses")]
    assert len(used) > 20
    assert [item for item in used if not item.startswith("./") and not COMMIT.search(item)] == []


def test_every_image_from_elsewhere_is_pinned_to_its_content() -> None:
    used, stages = [], set()
    for path in (*ROOT.glob("infra/*/Dockerfile"), *ROOT.glob("apps/*/Dockerfile")):
        lines = re.findall(r"^FROM (\S+)(?: AS (\S+))?", path.read_text(), re.MULTILINE)
        stages |= {name for _, name in lines}
        used += [image for image, _ in lines if image not in stages]
        used += re.findall(r"^COPY --from=(\S+/\S+)", path.read_text(), re.MULTILINE)
    for path in (*ROOT.glob("compose*.yaml"), *(ROOT / ".github/workflows").glob("*.yml")):
        used += re.findall(r"^\s*image: ([^\s\[]\S*)", path.read_text(), re.MULTILINE)
    assert len(used) > 15
    assert [item for item in used if not DIGEST.search(item) and not OWN_IMAGE.match(item)] == []


def test_the_model_is_offered_nothing_to_call() -> None:
    local = Ollama("http://model", "a").body(QUESTION, OPTIONS)
    hosted = OpenAICompatible("http://model", "a", "key").body(QUESTION, {})
    assert set(local) == {"model", "system", "prompt", "truncate", "options"}
    assert set(hosted) == {"model", "messages"}


@pytest.mark.parametrize("name", PROMPTS)
def test_the_instructions_to_the_model_may_be_read_by_anybody(name: str) -> None:
    text = files("pulli.prompts").joinpath(name).read_text()
    assert masked(text) == text
    assert not re.search(r"\b[\w.+-]+@[\w-]+\.\w+|\b\d{12}\b|https?://", text)


def test_the_index_holds_the_library_and_nothing_else(index: Index, library: Library) -> None:
    held = index._vectors.get()
    assert set(held["ids"]) == set(library.controls)
    texts = dict(zip(held["ids"], held["documents"] or [], strict=True))
    assert all(texts[slug].startswith(control.title) for slug, control in library.controls.items())


async def test_logs_and_traces_hold_numbers_and_never_the_text_of_a_run(
    library: Library, index: Index, kolam: Kolam, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    kept, provider = InMemorySpanExporter(), TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(kept))
    monkeypatch.setattr(telemetry, "tracer", provider.get_tracer("pulli"))
    caplog.set_level(logging.DEBUG, "pulli")
    code = block("") + ACCESS
    state, *_ = await Bench(library, index, kolam).run(
        fenced(code), fenced(TLS + KMS), request="A bucket for zebrafish"
    )
    told = "".join(json.dumps([item.name, dict(item.attributes or {})]) for item in kept.get_finished_spans())
    told += "".join(telemetry.JsonLines().format(record) for record in caplog.records)
    assert state.outcome and "generate" in told
    assert "zebrafish" not in told and "aws_s3_bucket" not in told


@pytest.mark.sandbox
async def test_the_box_for_code_has_no_way_out() -> None:
    code, said, error = await docker(
        *("run", *LIMITS, "--entrypoint", "python", "pulli/sandbox:local", "-c", WAYS_OUT), given=b""
    )
    assert (code, said.split()) == (0, ["tried"]), error


def test_the_library_for_the_search_reports_nothing_to_its_maker() -> None:
    assert Index and os.environ["ORT_DISABLE_TELEMETRY"] == "1"
    assert "ORT_DISABLE_TELEMETRY=1" in (ROOT / "apps/api/Dockerfile").read_text().split(" AS app")[1]
