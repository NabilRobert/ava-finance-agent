"""Every run leaves a trace (P9): a span per run, per table and per page, and no content."""

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan

from ava.metadata.writer import record_requests
from pipeline.ingest.run import IngestTarget, ingest
from tests.conftest import Databases
from tests.factories import request
from tests.spans import EXPORTER, named

pytestmark = pytest.mark.usefixtures("spans")


def _by_name(name: str) -> ReadableSpan:
    matches = named(EXPORTER, name)
    assert len(matches) == 1, f"expected one {name!r} span, got {len(matches)}"
    return matches[0]


async def test_an_ingest_run_has_a_span_per_run_table_and_page(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request()])
    await ingest(ingest_target)
    run_span, table_span = _by_name("ingest"), _by_name("ingest requests")
    assert table_span.parent is not None and run_span.context is not None
    assert table_span.parent.span_id == run_span.context.span_id
    assert table_span.attributes is not None
    assert table_span.attributes["ava_pipeline.rows_inserted"] == 1
    load = _by_name("load_page")
    assert load.attributes is not None
    assert load.attributes["db.collection.name"] == "raw_requests"


async def test_a_failed_page_marks_its_span_with_the_error_type(
    databases: Databases, ingest_target: IngestTarget
) -> None:
    async with databases.app.begin() as connection:
        await record_requests(connection, [request()])
    ingest_target.warehouse.execute("DROP TABLE raw_requests")
    with pytest.raises(Exception, match="raw_requests"):
        await ingest(ingest_target)
    failed = _by_name("load_page")
    assert failed.attributes is not None
    assert failed.attributes["error.type"] == "CatalogException"
    assert failed.status.status_code == trace.StatusCode.ERROR
    # The exception's text can carry a URL or a value: never in the span (rule 5).
    assert failed.events == () and failed.status.description is None
