"""Entries from a message (D20): drafted by the rules, saved only on the person's ✅."""

import asyncio
import uuid

import httpx
from sqlalchemy import Table, func, select

from ava.content.tables import entry_drafts, ledger_entries
from ava.entries.search import EntryQuery, find_entries
from ava.metadata.records import Owner
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.entry_json import EntryDraftJson


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    response = await client.post(
        "/v1/entries/drafts", json={"user_id": str(user_id), "text": text}, headers=headers()
    )
    return response.json()


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **corrections: object
) -> httpx.Response:
    body = {"user_id": str(user_id), **corrections}
    return await client.post(f"/v1/entries/drafts/{draft_id}/confirm", json=body, headers=headers())


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


async def test_a_message_becomes_a_draft_and_the_confirm_saves_it(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 35rb")
        saved = (await _confirm(client, user_id, draft["draft_id"])).json()
    assert (draft["status"], draft["amount_minor"], draft["category"]) == ("draft", 35000, "Makan")
    assert (saved["status"], saved["amount_minor"], saved["direction"]) == (
        "saved",
        35000,
        "spending",
    )
    assert await _count(databases, entry_drafts) == 0
    async with databases.owner.connect() as connection:
        kinds = sorted((await connection.scalars(select(requests.c.kind))).all())
    assert kinds == ["confirm", "draft"]


async def test_nothing_is_saved_until_the_person_confirms(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "kopi 35rb")
    assert (await _count(databases, entry_drafts), await _count(databases, ledger_entries)) == (
        1,
        0,
    )


async def test_income_is_kept_apart_from_spending_in_the_totals(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for text in ("gaji 5jt", "makan siang 50rb", "kopi 25rb"):
            await _confirm(client, user_id, (await _draft(client, user_id, text))["draft_id"])
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.owner.connect() as connection:
        found = await find_entries(connection, owner, EntryQuery())
    assert found.totals == {"income": {"IDR": 5_000_000}, "spending": {"IDR": 75_000}}


async def test_an_ambiguous_amount_waits_for_the_person_to_choose(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 25")
        unchosen = await _confirm(client, user_id, draft["draft_id"])
        chosen = await _confirm(client, user_id, draft["draft_id"], amount_minor=25000)
    assert (draft["status"], draft["amount_choices"]) == ("choose_amount", [25, 25000])
    assert unchosen.status_code == 409
    assert chosen.json()["amount_minor"] == 25000
    async with databases.owner.connect() as connection:
        corrected = await connection.scalar(
            select(func.count()).select_from(steps).where(steps.c.step_kind == "correct")
        )
    assert corrected == 1


async def test_a_question_is_not_an_entry(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        result = await _draft(client, user_id, "berapa pengeluaran kopi bulan ini?")
    assert result["status"] == "not_an_entry"
    assert await _count(databases, entry_drafts) == 0


async def test_a_card_number_is_refused_and_never_stored(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        result = await _draft(client, user_id, "bayar 50rb kartu 4111 1111 1111 1111")
    assert result["status"] == "sensitive_number"
    assert await _count(databases, entry_drafts) == 0


async def test_another_currency_is_explained_not_guessed(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        result = await _draft(client, user_id, "netflix $10")
    assert (result["status"], result.get("why")) == ("unreadable", "foreign_currency")


async def test_nobody_else_can_confirm_or_discard_my_draft(databases: Databases) -> None:
    owner, stranger = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = (await _draft(client, owner, "kopi 35rb"))["draft_id"]
        confirmed = await _confirm(client, stranger, draft_id)
        discarded = await client.delete(
            f"/v1/entries/drafts/{draft_id}",
            params={"user_id": str(stranger)},
            headers={"X-Caller-Key": headers()["X-Caller-Key"]},
        )
    assert (confirmed.status_code, discarded.status_code) == (404, 404)
    assert await _count(databases, entry_drafts) == 1


async def test_the_owner_can_discard_a_draft(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = (await _draft(client, user_id, "kopi 35rb"))["draft_id"]
        response = await client.delete(
            f"/v1/entries/drafts/{draft_id}",
            params={"user_id": str(user_id)},
            headers={"X-Caller-Key": headers()["X-Caller-Key"]},
        )
    assert response.status_code == 200
    assert await _count(databases, entry_drafts) == 0


async def test_two_confirms_at_once_save_one_entry(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = (await _draft(client, user_id, "kopi 35rb"))["draft_id"]
        results = await asyncio.gather(*(_confirm(client, user_id, draft_id) for _ in range(5)))
    assert sorted(response.status_code for response in results) == [200, 404, 404, 404, 404]
    assert await _count(databases, ledger_entries) == 1
