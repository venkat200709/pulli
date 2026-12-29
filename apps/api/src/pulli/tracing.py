from collections.abc import Generator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

tracer = trace.get_tracer("pulli")


@contextmanager
def span(name: str, **attributes: str | int | float) -> Generator[Span]:
    with tracer.start_as_current_span(name, attributes=attributes, record_exception=False) as current:
        try:
            yield current
        except Exception as error:
            current.set_status(Status(StatusCode.ERROR, type(error).__name__))
            raise
