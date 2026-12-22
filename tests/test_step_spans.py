"""Ava's steps as spans for agent-observability (D33): what she did, never what was said."""

import json
import uuid
from datetime import date

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select

from ava.content.tables import ledger_entries
from ava.metadata.tables import requests
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.scripted_model import scripted_model, services_with

PRIVATE_NAME = "Toko Rahasia Kenanga"
QUESTION = "Berapa aku belanja di Toko Rahasia Kenanga bulan Maret?"
ANSWER = "Kamu belanja Rp350.000 di Toko Rahasia Kenanga."
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


async def _ask_about_a_secret(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name=PRIVATE_NAME,
                amount_minor=350_000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    services = services_with(scripted_model(MARCH, lambda _results: ANSWER))
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": QUESTION}
        await client.post("/v1/questions", json=body, headers=headers())


async def test_each_step_of_an_answer_is_a_span(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    await _ask_about_a_secret(databases)
    names = {span.name for span in spans.get_finished_spans()}
    assert {"ava gate", "ava generate"} <= names
    generate = next(span for span in spans.get_finished_spans() if span.name == "ava generate")
    assert generate.attributes is not None
    assert generate.attributes["ava.request.kind"] == "ask"
    assert "gen_ai.usage.input_tokens" in generate.attributes


async def test_the_model_and_tool_calls_are_traced_too(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    await _ask_about_a_secret(databases)
    tool_spans = [
        span
        for span in spans.get_finished_spans()
        if (span.attributes or {}).get("gen_ai.tool.name") == "find_my_entries"
    ]
    assert tool_spans


async def test_no_span_holds_the_question_the_answer_or_an_entry(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    await _ask_about_a_secret(databases)
    every_value = json.dumps(
        [dict(span.attributes or {}) for span in spans.get_finished_spans()], default=str
    )
    every_event = json.dumps(
        [
            dict(event.attributes or {})
            for span in spans.get_finished_spans()
            for event in span.events
        ],
        default=str,
    )
    for secret in ("Rahasia", "Kenanga", "350000", "350.000"):
        assert secret not in every_value
        assert secret not in every_event


async def test_the_request_row_links_to_its_trace(
    databases: Databases, spans: InMemorySpanExporter
) -> None:
    await _ask_about_a_secret(databases)
    generate = next(span for span in spans.get_finished_spans() if span.name == "ava generate")
    async with databases.owner.connect() as connection:
        trace_id = await connection.scalar(select(requests.c.trace_id))
    assert generate.context is not None
    assert trace_id == format(generate.context.trace_id, "032x")
