"""Asking a question: streamed, cited, grounded, owner-locked and capped (A5-A9, N1)."""

import json
import uuid
from datetime import UTC, date, datetime

from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import select

from ava.ask.answer import AskServices
from ava.content.tables import ledger_entries, model_spend
from ava.limits.budget import spend_day
from ava.metadata.tables import requests, steps

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import failing_model, found_entries, scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


async def _add_entry(
    databases: Databases, user_id: uuid.UUID, name: str = "Internet bill"
) -> uuid.UUID:
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name=name,
                amount_minor=350000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    return entry_id


async def _ask(
    databases: Databases, user_id: uuid.UUID, services: AskServices
) -> tuple[int, list[dict[str, object]]]:
    async with ava_client(databases.app, services) as client:
        question = {
            "user_id": str(user_id),
            "question": "What did I pay for internet before April?",
        }
        response = await client.post("/v1/questions", json=question, headers=headers())
    if response.headers["content-type"].startswith("application/json"):
        return response.status_code, [response.json()]
    return response.status_code, [json.loads(line) for line in response.text.splitlines()]


def _cite_everything(results: list[ToolReturnPart]) -> str:
    entry_ids = [entry["entry_id"] for entry in found_entries(results)]
    return "You paid 350,000 IDR " + " ".join(f"[entry:{entry_id}]" for entry_id in entry_ids)


async def test_an_answer_streams_and_cites_the_entries_it_used(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    entry_id = await _add_entry(databases, user_id)
    status, events = await _ask(
        databases, user_id, services_with(scripted_model(MARCH, _cite_everything))
    )
    done = events[-1]
    assert status == 200
    assert events[0]["type"] == "text"
    assert (done["type"], done["is_grounded"], done["citations"]) == ("done", True, [str(entry_id)])
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(requests.c.status)) == "succeeded"
        assert (await connection.scalar(select(model_spend.c.spent_microusd)) or 0) > 0


async def test_an_answer_citing_an_entry_it_did_not_retrieve_is_flagged(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    invented = scripted_model(None, lambda _results: f"You paid 1 IDR [entry:{uuid.uuid4()}]")
    _, events = await _ask(databases, user_id, services_with(invented))
    assert events[-1]["is_grounded"] is False
    assert any("couldn't tie this answer" in str(event.get("text", "")) for event in events)
    async with databases.owner.connect() as connection:
        failed_step = await connection.scalar(
            select(steps.c.error_type).where(steps.c.status == "failed")
        )
    assert failed_step == "ungrounded"


async def test_one_owner_never_retrieves_another_owners_entries(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    mine = await _add_entry(databases, me)
    await _add_entry(databases, someone_else, name="Internet bill of someone else")
    _, events = await _ask(databases, me, services_with(scripted_model(MARCH, _cite_everything)))
    assert events[-1]["citations"] == [str(mine)]


async def test_a_question_is_refused_once_today_s_budget_is_spent(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:  # a whole month's budget, spent today
        today = spend_day(datetime.now(UTC))
        await connection.execute(model_spend.insert().values(day=today, spent_microusd=10_000_000))
    status, events = await _ask(
        databases, user_id, services_with(scripted_model(MARCH, _cite_everything))
    )
    assert (status, events[0]["reason"]) == (503, "budget_exhausted")


async def test_a_model_error_is_recorded_as_a_failed_step(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    _, events = await _ask(databases, user_id, services_with(failing_model()))
    assert events[-1]["type"] == "error"
    async with databases.owner.connect() as connection:
        recorded = (await connection.execute(select(requests.c.status))).scalar_one()
        error = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "generate")
        )
    assert (recorded, error) == ("failed", "model_error")


async def test_finding_no_entries_is_recorded_but_still_answered(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    nothing = scripted_model(MARCH, lambda _results: "You have no internet payments in March.")
    status, events = await _ask(databases, user_id, services_with(nothing))
    assert (status, events[-1]["type"], events[-1]["is_grounded"]) == (200, "done", True)
    async with databases.owner.connect() as connection:
        failed = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "find_entries")
        )
    assert failed == "empty_retrieval"
