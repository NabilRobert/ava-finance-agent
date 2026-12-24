"""Bad input is a clear 422 before it reaches Postgres (src/ava/request/fields.py): a NUL character,
a name of only spaces, an id past bigint, an idempotency key longer than its column."""

import uuid
from datetime import date

from ava.agreement import CURRENT_VERSION
from ava.content.tables import ledger_entries

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, admin_headers, ava_client, headers

CALLER = {"X-Caller-Key": CALLER_KEY}
UNPROCESSABLE = 422
PAST_BIGINT = 10**20


def _form(user_id: uuid.UUID, **changes: object) -> dict[str, object]:
    form: dict[str, object] = {
        "user_id": str(user_id),
        "transaction_name": "Kopi",
        "amount_minor": 25_000,
        "occurred_on": "2026-12-01",
    }
    return form | changes


async def _saved_entry(databases: Databases, user_id: uuid.UUID) -> uuid.UUID:
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name="kopi",
                amount_minor=35_000,
                currency="IDR",
                occurred_on=date(2026, 12, 1),
            )
        )
    return entry_id


async def test_a_nul_character_in_any_stored_name_is_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    entry_id = await _saved_entry(databases, me)
    person = {
        "telegram_user_id": 777,
        "display_name": "Ana\x00",
        "accepted_version": CURRENT_VERSION,
    }
    renamed = {"user_id": str(me), "transaction_name": "kopi\x00"}
    business = {"user_id": str(me), "name": "Warung\x00"}
    async with ava_client(databases.app) as client:
        responses = [
            await client.post(
                "/v1/entries/drafts/form",
                json=_form(me, transaction_name="Kopi\x00"),
                headers=headers(),
            ),
            await client.patch(f"/v1/entries/{entry_id}", json=renamed, headers=CALLER),
            await client.post("/v1/people/telegram", json=person, headers=CALLER),
            await client.post("/v1/businesses", json=business, headers=admin_headers()),
        ]
    assert [response.status_code for response in responses] == [UNPROCESSABLE] * len(responses)


async def test_a_nul_character_in_a_message_is_dropped_not_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/entries/drafts",
            json={"user_id": str(me), "text": "kopi\x00 25rb"},
            headers=headers(),
        )
    assert (response.status_code, response.json()["status"]) == (200, "draft")


async def test_names_of_only_spaces_are_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        entry = await client.post(
            "/v1/entries/drafts/form", json=_form(me, transaction_name="   "), headers=headers()
        )
        business = await client.post(
            "/v1/businesses", json={"user_id": str(me), "name": "   "}, headers=admin_headers()
        )
    assert (entry.status_code, business.status_code) == (UNPROCESSABLE, UNPROCESSABLE)


async def test_names_are_kept_without_their_outer_spaces(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await client.post(
            "/v1/entries/drafts/form",
            json=_form(me, transaction_name="  Kopi  "),
            headers=headers(),
        )
    assert draft.json()["transaction_name"] == "Kopi"


async def test_a_telegram_id_past_bigint_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{PAST_BIGINT}", headers=CALLER)
        made = await client.post(
            "/v1/people/telegram",
            json={"telegram_user_id": PAST_BIGINT, "display_name": "Ana"},
            headers=CALLER,
        )
    assert (found.status_code, made.status_code) == (UNPROCESSABLE, UNPROCESSABLE)


async def test_an_idempotency_key_longer_than_200_characters_is_refused(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/entries/drafts/form", json=_form(me), headers=headers("k" * 201)
        )
    assert response.status_code == UNPROCESSABLE
