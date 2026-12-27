"""The admin's activity dashboard (D33): Ava's requests, steps and grades, never the text."""

import json
import uuid
from datetime import date

import httpx

from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.activity_json import ActivityJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
QUESTION = "Berapa aku bayar ke Toko Kenanga bulan Maret?"


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID) -> None:
    body = {"user_id": str(user_id), "question": QUESTION}
    await client.post("/v1/questions", json=body, headers=headers())


async def _with_an_entry(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Toko Kenanga",
                amount_minor=350_000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    return user_id


async def _activity(databases: Databases, answer: str, **filters: str) -> ActivityJson:
    user_id = await _with_an_entry(databases)
    services = services_with(scripted_model(MARCH, lambda _results: answer))
    async with ava_client(databases.app, services) as client:
        await _ask(client, user_id)
        response = await client.get("/v1/admin/activity", params=filters, headers=admin_headers())
    assert response.status_code == 200
    return response.json()


async def test_only_the_admin_sees_the_activity(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get("/v1/admin/activity", headers=admin_headers(admin_key=None))
    assert response.status_code == 401


async def test_each_request_shows_its_steps_and_grades(databases: Databases) -> None:
    # Cites nothing and states a figure no tool gave, so it is warned about and failed (D122).
    shown = await _activity(databases, "Kamu bayar Rp999.000.")
    [asked] = shown["requests"]
    assert (asked["kind"], asked["status"]) == ("ask", "failed")
    assert {"gate", "find_entries", "generate", "grounding_check"} <= {
        step["step_kind"] for step in asked["steps"]
    }
    assert {grade["grader"]: grade["passed"] for grade in asked["grades"]} == {
        "grounded": False,
        "numbers_from_tools": False,
        "no_leak": True,
        "no_advice": True,
    }
    rates = {
        rate["grader"]: (rate["graded"], rate["passed"]) for rate in shown["summary"]["grades"]
    }
    assert rates["grounded"] == (1, 0)


async def test_the_dashboard_never_shows_what_was_said(databases: Databases) -> None:
    shown = json.dumps(await _activity(databases, "Kamu bayar Rp350.000 ke Toko Kenanga."))
    assert "Kenanga" not in shown
    assert "350000" not in shown


async def test_problems_only_leaves_out_requests_that_went_well(databases: Databases) -> None:
    user_id = await _with_an_entry(databases)
    services = services_with(scripted_model(MARCH, lambda _results: "Kamu bayar Rp350.000."))
    async with ava_client(databases.app, services) as client:
        await _ask(client, user_id)  # cites nothing: a problem
        draft_body = {"user_id": str(user_id), "text": "kopi 35rb"}
        await client.post("/v1/entries/drafts", json=draft_body, headers=headers())  # fine
        everything = await client.get("/v1/admin/activity", headers=admin_headers())
        problems = await client.get(
            "/v1/admin/activity", params={"only_problems": "true"}, headers=admin_headers()
        )
    assert {r["kind"] for r in everything.json()["requests"]} == {"ask", "draft"}
    assert [r["kind"] for r in problems.json()["requests"]] == ["ask"]
