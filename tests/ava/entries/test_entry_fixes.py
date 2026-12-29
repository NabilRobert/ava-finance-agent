"""The admin fixes someone's saved entry from Proses Yosan (D33 addendum, agreement v4):
only a person on v4, only the fields Yosan reads, with a record of each fix and what the
web back end needs to tell the person on Telegram."""

import uuid
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import RowMapping, delete, select, update

from ava.agreement import CURRENT_VERSION, REQUIRED_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.fix_tables import entry_fixes
from ava.content.tables import ledger_entries, users
from ava.metadata.vocabulary import AgreementChannel

from ...conftest import Databases
from ...support.ava_client import add_person, admin_headers, ava_client, headers

TELEGRAM_ID = 777000111


async def _join_telegram(
    databases: Databases, user_id: uuid.UUID, version: int, language: str = "id"
) -> None:
    """The person links Telegram, writing in `language`, on this agreement version."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(telegram_user_id=TELEGRAM_ID, language=language)
        )
        await record_acceptance(
            connection, user_id, version, AgreementChannel.WEB, datetime.now(UTC)
        )


async def _saved(client: httpx.AsyncClient, user_id: uuid.UUID) -> tuple[str, str]:
    """A message read into a draft and saved: the draft's request id and the entry's id."""
    body = {"user_id": str(user_id), "text": "kopi 25rb", "channel": "telegram"}
    draft = (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = (await client.post(path, json={"user_id": str(user_id)}, headers=headers())).json()
    return draft["request_id"], saved["entry_id"]


async def _fix(
    client: httpx.AsyncClient, entry_id: str, request_id: str, **changes: object
) -> httpx.Response:
    body = {"admin_user_id": str(uuid.uuid4()), "request_id": request_id, **changes}
    return await client.patch(f"/v1/admin/entries/{entry_id}", json=body, headers=admin_headers())


async def _fixes(databases: Databases) -> list[RowMapping]:
    async with databases.owner.connect() as connection:
        return list((await connection.execute(select(entry_fixes))).mappings())


async def test_a_fix_changes_the_entry_and_says_whom_to_tell(databases: Databases) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        await _join_telegram(databases, someone, CURRENT_VERSION)
        response = await _fix(client, entry_id, request_id, category="Hiburan")
    assert response.status_code == 200, response.text
    fixed = response.json()
    assert fixed["entry"]["category"] == "Hiburan"
    assert fixed["changes"] == {"category": {"before": "Makan", "after": "Hiburan"}}
    assert (fixed["telegram_user_id"], fixed["language"]) == (TELEGRAM_ID, "id")
    [kept] = await _fixes(databases)
    assert kept["changes"] == fixed["changes"]
    assert str(kept["entry_id"]) == entry_id


async def test_someone_not_yet_on_the_required_version_cannot_be_fixed(
    databases: Databases,
) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        await _join_telegram(databases, someone, REQUIRED_VERSION - 1)
        response = await _fix(client, entry_id, request_id, category="Hiburan")
    assert response.status_code == 403, response.text
    assert response.json()["reason"] == "agreement_needed"
    assert await _fixes(databases) == []


async def test_an_entry_that_isnt_the_storys_owners_is_not_found(databases: Databases) -> None:
    owner = await add_person(databases.app)
    other = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        _, entry_id = await _saved(client, owner)
        other_request, _ = await _saved(client, other)
        response = await _fix(client, entry_id, other_request, category="Hiburan")
    assert response.status_code == 404
    assert response.json()["status"] == "entry_not_found"


async def test_a_fix_that_changes_nothing_records_nothing(databases: Databases) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        response = await _fix(client, entry_id, request_id, category="Makan")
    assert response.json()["changes"] == {}
    assert await _fixes(databases) == []


async def test_deleting_the_entry_deletes_its_fixes(databases: Databases) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        await _fix(client, entry_id, request_id, transaction_name="kopi susu")
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(ledger_entries).where(ledger_entries.c.entry_id == uuid.UUID(entry_id))
        )
    assert await _fixes(databases) == []


async def test_only_the_admin_can_fix(databases: Databases) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        body = {"admin_user_id": str(uuid.uuid4()), "request_id": request_id, "category": "Hiburan"}
        path = f"/v1/admin/entries/{entry_id}"
        response = await client.patch(path, json=body, headers=admin_headers(admin_key=None))
    assert response.status_code in (401, 403)


async def test_an_admin_fix_with_a_card_number_in_the_name_is_refused(
    databases: Databases,
) -> None:
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        await _join_telegram(databases, someone, CURRENT_VERSION)
        response = await _fix(client, entry_id, request_id, transaction_name="4111111111111111")
    assert response.status_code == 422, response.text
    assert response.json()["status"] == "sensitive_number"  # bug 124
    assert await _fixes(databases) == []


@pytest.mark.parametrize(("switch", "told_in"), [("off", "en"), ("on", "ja")])
async def test_a_fix_tells_a_saved_japanese_as_the_switch_says(
    databases: Databases, request: pytest.FixtureRequest, switch: str, told_in: str
) -> None:
    # D154, bug 203: the chat that tells the fix is told English while Japanese is off.
    if switch == "on":
        request.getfixturevalue("japanese_on")
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        request_id, entry_id = await _saved(client, someone)
        await _join_telegram(databases, someone, CURRENT_VERSION, language="ja")
        response = await _fix(client, entry_id, request_id, category="Hiburan")
    assert response.json()["language"] == told_in
