"""OpenTelemetry traces for every pipeline run (P9), viewed in agent-observability.

Follows agent-observability's conventions (docs/conventions.md at bf2bcf7):
`service.name`, a stable `error.type` on failures, this project's own
attributes under `ava_pipeline.*`, database spans with `db.*` attributes, and
no content: names, counts and timings only (D2).

Tracing is off unless OTEL_EXPORTER_OTLP_ENDPOINT is set (for example
http://127.0.0.1:4318, agent-observability's viewer). The CLI flushes spans
before it exits, so a run's last spans aren't lost.
"""

from collections.abc import Generator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Span, SpanKind, Status, StatusCode
from opentelemetry.util.types import AttributeValue

from ava.telemetry import configure_tracing as configure_service_tracing

SERVICE_NAME = "ava-pipeline"

tracer = trace.get_tracer(SERVICE_NAME)


def configure_tracing() -> TracerProvider | None:
    """Starts exporting the pipeline's spans if an endpoint is set (ava/telemetry.py)."""
    return configure_service_tracing(SERVICE_NAME)


@contextmanager
def traced(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, AttributeValue] | None = None,
) -> Generator[Span]:
    """A span that, on an exception, records `error.type` as the exception's class, and
    never the exception's text, which can carry a URL (ava/telemetry.py)."""
    with tracer.start_as_current_span(
        name,
        kind=kind,
        attributes=attributes,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception as error:
            span.set_attribute("error.type", type(error).__name__)
            span.set_status(Status(StatusCode.ERROR))
            raise
