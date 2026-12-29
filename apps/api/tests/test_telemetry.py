import json
import logging

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from pulli import telemetry
from pulli.library import Library
from pulli.seal import Kolam
from pulli.stages.retrieve import Index
from tests.fakes import ACCESS, KMS, TLS, Bench, block, fenced


async def test_every_stage_of_a_run_is_in_one_trace(
    library: Library, index: Index, kolam: Kolam, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = InMemorySpanExporter()
    provider = TracerProvider(id_generator=telemetry.RunIds())
    provider.add_span_processor(SimpleSpanProcessor(kept))
    monkeypatch.setattr(telemetry, "tracer", provider.get_tracer("pulli"))
    telemetry.open_trace("run-1")
    with telemetry.within_run("run-1"), telemetry.span("work"):
        await Bench(library, index, kolam).run(fenced(block("") + ACCESS), fenced(TLS + KMS))
    spans = kept.get_finished_spans()
    first = next(item for item in spans if item.name == "run")
    work = next(item for item in spans if item.name == "work")
    assert {item.context.trace_id for item in spans} == {first.context.trace_id}
    assert work.parent is not None and work.parent.span_id == first.context.span_id
    stages = {"understand", "retrieve", "generate", "screen", "validate", "check", "repair", "prove"}
    assert stages <= {item.name for item in spans}


def test_a_log_line_names_its_run_and_trace() -> None:
    record = logging.LogRecord("pulli", logging.INFO, __file__, 1, "started", None, None)
    with telemetry.within_run("run-1"):
        line = json.loads(telemetry.JsonLines().format(record))
    assert (line["run"], line["message"]) == ("run-1", "started")
    assert line["trace"] == trace.format_trace_id(telemetry.root_of("run-1").trace_id)
