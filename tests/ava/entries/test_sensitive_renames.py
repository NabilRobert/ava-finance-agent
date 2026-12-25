"""A name with a card or account number is refused wherever it comes in (bug 124).

A new draft's message is refused when it looks like it carries a card or account number
(drafts.py). A draft's or a saved entry's new name, the web form's name and the name a
receipt upload keeps pass the same check, so none can store what a message couldn't.
"""

import uuid

import httpx
from sqlalchemy import select

from ava.content.tables import entry_drafts, ledger_entries

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg

CARD_NAME = "kartu 4111111111111111"  # a test card number that passes the Luhn check


async def _draft_id(client: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()[
        "draft_id"
    ]


async def _saved_entry_id(client: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    draft_id = await _draft_id(client, user_id)
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    saved = await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    return saved.json()["entry_id"]


async def _names(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        drafted = list(await connection.scalars(select(entry_drafts.c.transaction_name)))
        saved = list(await connection.scalars(select(ledger_entries.c.transaction_name)))
    return drafted + saved


async def test_draft_rename_with_a_card_number_is_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _draft_id(client, me)
        body = {"user_id": str(me), "transaction_name": CARD_NAME}
        path = f"/v1/entries/drafts/{draft_id}"
        response = await client.patch(path, json=body, headers=headers())
    assert response.status_code == 422, response.text
    assert response.json()["status"] == "sensitive_number"
    assert not any("4111" in name for name in await _names(databases))


async def test_saved_entry_rename_with_a_card_number_is_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        entry_id = await _saved_entry_id(client, me)
        body = {"user_id": str(me), "transaction_name": CARD_NAME}
        caller = {"X-Caller-Key": CALLER_KEY}
        response = await client.patch(f"/v1/entries/{entry_id}", json=body, headers=caller)
    assert response.status_code == 422, response.text
    assert response.json()["status"] == "sensitive_number"
    assert not any("4111" in name for name in await _names(databases))


async def test_a_rename_with_an_ordinary_long_number_still_goes_through(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _draft_id(client, me)
        body = {"user_id": str(me), "transaction_name": "token listrik 2026"}
        path = f"/v1/entries/drafts/{draft_id}"
        response = await client.patch(path, json=body, headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()["transaction_name"] == "token listrik 2026"


async def test_a_form_entry_named_with_a_card_number_is_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    body = {
        "user_id": str(me),
        "transaction_name": CARD_NAME,
        "amount_minor": 35000,
        "direction": "spending",
        "occurred_on": "2026-11-20",
    }
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/entries/drafts/form", json=body, headers=headers())
    assert response.json()["status"] == "sensitive_number"
    assert await _names(databases) == []


async def test_a_receipt_upload_naming_a_new_entry_with_a_card_number_is_refused(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    form = attach_form(me, transaction_name=CARD_NAME)
    upload = {"file": ("struk.jpg", jpeg(400, 300), "image/jpeg")}
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/attachments", data=form, files=upload, headers=headers())
    assert response.status_code == 422, response.text
    assert "sensitive_number" in response.text
    assert await _names(databases) == []
