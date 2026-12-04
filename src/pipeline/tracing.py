"""OpenTelemetry traces for every pipeline run (P9), viewed in agent-observability.

Follows agent-observability's conventions (docs/conventions.md at bf2bcf7):
`service.name`, a stable `error.type` on failures, this project's own
attributes under `ava_pipeline.*`, database spans with `db.*` attributes, and
no content: names, counts and timings only (D2).

Tracing is off unless OTEL_EXPORTER_OTLP_ENDPOINT is set (for example
http://127.0.0.1:4318, agent-observability's viewer). The CLI flushes spans
before it exits, so a run's last spans aren't lost.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, SpanKind
from opentelemetry.util.types import AttributeValue

SERVICE_NAME = "ava-pipeline"
ENDPOINT_ENV = "OTEL_EXPORTER_OTLP_ENDPOINT"

tracer = trace.get_tracer(SERVICE_NAME)


def configure_tracing() -> TracerProvider | None:
    """Starts exporting spans if an endpoint is set; returns the provider to shut down."""
    if not os.environ.get(ENDPOINT_ENV):
        return None
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


@contextmanager
def traced(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: dict[str, AttributeValue] | None = None,
) -> Generator[Span]:
    """A span that, on an exception, records `error.type` as the exception's class."""
    with tracer.start_as_current_span(name, kind=kind, attributes=attributes) as span:
        try:
            yield span
        except Exception as error:
            span.set_attribute("error.type", type(error).__name__)
            raise
