"""A draft read as a payment that is really a new debt (D162): it becomes a draft of that debt,
and no spending is saved."""

import uuid
from datetime import timedelta

import httpx
from sqlalchemy import func, select

from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_fixtures import NOW, switch_assets
from ...support.loan_drafts import change_draft, confirm, draft_from, owed, person_owing

PAYMENT = "cicilan motor 1,2jt"


async def _as_debt(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> httpx.Response:
    path = f"/v1/entries/drafts/{draft_id}/as-debt"
    return await client.post(path, json={"user_id": str(user_id)}, headers=headers())


async def _entries_saved(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(ledger_entries)) or 0


async def test_a_payment_becomes_a_draft_of_a_new_debt(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], amount_minor=1_300_000)
        debt = (await _as_debt(client, me, draft["draft_id"])).json()
    assert (debt["status"], debt["side"], debt["kind"]) == ("draft", "owed", "loan")
    assert (debt["name"], debt["amount_minor"], debt["unit"]) == (
        draft["transaction_name"],
        1_300_000,  # as the person changed it
        "IDR",
    )
    assert debt["holding_id"] is None  # a new debt, never an update of the loan it fitted
    assert await owed(databases, me) == 15_000_000  # nothing is saved before its own confirm


async def test_confirming_the_debt_adds_it_and_saves_no_spending(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        debt = (await _as_debt(client, me, draft["draft_id"])).json()
        path = f"/v1/holdings/drafts/{debt['draft_id']}/confirm"
        saved = await client.post(path, params={"user_id": str(me)}, headers=headers())
        gone = await confirm(client, me, draft["draft_id"])
    assert saved.json()["status"] == "saved"
    assert await owed(databases, me) == 16_200_000
    assert gone["status"] == "draft_not_found"  # the spending's draft went with the swap
    assert await _entries_saved(databases) == 0


async def test_the_debts_card_shows_today_as_any_new_debts_does(databases: Databases) -> None:
    """Its confirm saves the day of the confirm (AS13), never the payment's."""
    me, _loan = await person_owing(databases)
    message = {"user_id": str(me), "text": "utang budi 1jt"}
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await change_draft(client, me, draft["draft_id"], occurred_on="2026-12-20")
        debt = (await _as_debt(client, me, draft["draft_id"])).json()
        typed = await client.post("/v1/holdings/drafts", json=message, headers=headers())
    assert debt["on_day"] == typed.json()["on_day"]


async def test_the_ask_thread_no_longer_shows_the_payment_as_waiting(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    message = {"user_id": str(me), "text": PAYMENT, "channel": "web"}
    async with ava_client(databases.app) as client:
        draft = await client.post("/v1/entries/drafts", json=message, headers=headers())
        await _as_debt(client, me, draft.json()["draft_id"])
        thread = await client.get("/v1/chat", params={"user_id": str(me)}, headers=headers())
    assert thread.json()["messages"][0]["outcome"] == "discarded"


async def test_a_second_tap_finds_the_draft_gone(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        await _as_debt(client, me, draft["draft_id"])
        again = await _as_debt(client, me, draft["draft_id"])
    assert (again.status_code, again.json()["status"]) == (404, "draft_not_found")


async def test_someone_elses_draft_is_not_found(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    other, _other_loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        answer = await _as_debt(client, other, draft["draft_id"])
        still_there = await confirm(client, me, draft["draft_id"])
    assert answer.status_code == 404
    assert still_there["status"] == "saved"


async def test_with_assets_off_the_spending_draft_stays(databases: Databases) -> None:
    me, _loan = await person_owing(databases)
    async with ava_client(databases.app) as client:
        draft = await draft_from(client, me, PAYMENT)
        async with databases.owner.begin() as connection:
            await switch_assets(connection, me, is_on=False, at=NOW + timedelta(days=1))
        answer = (await _as_debt(client, me, draft["draft_id"])).json()
        saved = await confirm(client, me, draft["draft_id"])
    assert (answer["status"], answer["reason"]) == ("refused", "assets_off")
    assert saved["status"] == "saved"
