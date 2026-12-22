"""Every run leaves a trace (P9): a span per run and per step (lake, warehouse, deletions,
D45), and no content."""

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan

from ava.metadata.writer import record_requests
from pipeline.ingest import run as ingest_run
from pipeline.ingest.run import IngestTarget, ingest
from tests.conftest import Databases
from tests.support.factories import request
from tests.support.spans import EXPORTER, named

pytestmark = pytest.mark.usefixtures("spans")


def _by_name(name: str) -> ReadableSpan:
    matches = named(EXPORTER, name)
    assert len(matches) == 1, f"expected one {name!r} span, got {len(matches)}"
    return matches[0]


async def test_an_ingest_run_has_a_span_per_run_and_step(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request()])
    await ingest(ingest_target)
    run_span = _by_name("ingest")
    assert run_span.context is not None
    for step in ("load lake", "load warehouse", "apply deletions"):
        step_span = _by_name(step)
        assert step_span.parent is not None
        assert step_span.parent.span_id == run_span.context.span_id
    assert run_span.attributes is not None
    assert run_span.attributes["ava_pipeline.rows_read.requests"] == 1


async def test_a_failed_step_marks_its_span_with_the_error_type(
    databases: Databases, ingest_target: IngestTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request()])

    def broken(*_: object) -> int:
        raise ValueError("a message that could carry a value")

    monkeypatch.setattr(ingest_run, "apply_all_deletions", broken)
    with pytest.raises(ValueError, match="carry a value"):
        await ingest(ingest_target)
    failed = _by_name("apply deletions")
    assert failed.attributes is not None
    assert failed.attributes["error.type"] == "ValueError"
    assert failed.status.status_code == trace.StatusCode.ERROR
    # The exception's text can carry a URL or a value: never in the span (rule 5).
    assert failed.events == () and failed.status.description is None
