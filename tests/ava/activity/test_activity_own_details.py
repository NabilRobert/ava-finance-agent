"""Proses Yosan shows requests in full for finding bugs: the admin's own, and those of
people who accepted agreement v3, which says so. Everyone else's stay metadata only, as v2
promised (D33, 2026-12-08)."""

import json
import uuid
from datetime import UTC, datetime

import httpx

from ava.agreement.acceptance import record_acceptance
from ava.metadata.vocabulary import AgreementChannel

from ...conftest import Databases
from ...support.activity_json import RequestActivityJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.entry_json import EntryDraftJson
from ...support.scripted_model import scripted_model, services_with

MESSAGE = "nonton doomsday 90rb tgl 16 dec jam 19.30"
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text, "channel": "web"}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _requests(
    client: httpx.AsyncClient, viewer: uuid.UUID | None
) -> list[RequestActivityJson]:
    params = {"viewer_user_id": str(viewer)} if viewer else {}
    response = await client.get("/v1/admin/activity", params=params, headers=admin_headers())
    assert response.status_code == 200
    return response.json()["requests"]


async def test_the_admins_own_message_shows_what_yosan_read(databases: Databases) -> None:
    admin = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, admin, MESSAGE)
        [drafted] = await _requests(client, admin)
    details = drafted["details"]
    assert details["message"] == MESSAGE
    assert details["read"]["transaction_name"] == "doomsday"
    assert (details["read"]["amount_minor"], details["read"]["occurred_time"]) == (90000, "19:30")
    assert details["draft"]["status"] == "draft"  # still waiting for Save


async def test_a_bare_amount_waiting_for_its_name_shows_no_nameless_draft(
    databases: Databases,
) -> None:
    admin = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, admin, "25rb")
        [drafted] = await _requests(client, admin)
    assert drafted["details"]["message"] == "25rb"
    assert "draft" not in drafted["details"]  # no draft yet: only its name finishes it


async def test_a_saved_entry_shows_as_it_is_now(databases: Databases) -> None:
    admin = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, admin, "kopi 25rb")
        path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        await client.post(path, json={"user_id": str(admin)}, headers=headers())
        listed = await _requests(client, admin)
    drafted = next(request for request in listed if request["kind"] == "draft")
    assert drafted["details"]["outcome"] == "saved"
    assert drafted["details"]["entry"]["transaction_name"] == "kopi"
    assert "draft" not in drafted["details"]  # saved: no draft waits any more


async def test_the_admins_own_question_shows_its_answer(databases: Databases) -> None:
    admin = await add_person(databases.app)
    services = services_with(scripted_model(MARCH, lambda _results: "Belum ada catatan Maret."))
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(admin), "question": "Maret kopi habis berapa?", "channel": "web"}
        await client.post("/v1/questions", json=body, headers=headers())
        [asked] = await _requests(client, admin)
    assert asked["details"]["message"] == "Maret kopi habis berapa?"
    assert asked["details"]["answer"].startswith("Belum ada catatan Maret.")


async def _accepted(databases: Databases, user_id: uuid.UUID, version: int) -> None:
    """Set after they wrote: nobody behind the newest agreement can write any more (D139)."""
    async with databases.owner.begin() as connection:
        await record_acceptance(
            connection, user_id, version, AgreementChannel.WEB, datetime.now(UTC)
        )


async def test_someone_who_accepted_v3_shows_in_full(databases: Databases) -> None:
    admin = await add_person(databases.app)
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, someone, MESSAGE)
        await _accepted(databases, someone, 3)
        [drafted] = await _requests(client, admin)
    assert drafted["details"]["read"]["transaction_name"] == "doomsday"


async def test_someone_still_on_v2_never_shows_what_was_said(databases: Databases) -> None:
    admin = await add_person(databases.app)
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, someone, MESSAGE)
        await _accepted(databases, someone, 2)
        [drafted] = await _requests(client, admin)
    assert draft["transaction_name"] == "doomsday"  # it was read, so there is something to hide
    assert drafted["details"] is None
    assert "doomsday" not in json.dumps(drafted)


async def test_someone_elses_request_never_shows_what_was_said(databases: Databases) -> None:
    admin = await add_person(databases.app)
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, someone, MESSAGE)
        [drafted] = await _requests(client, admin)
    assert drafted["details"] is None
    assert "doomsday" not in json.dumps(drafted)


async def test_without_the_admins_id_nothing_shows_in_full(databases: Databases) -> None:
    admin = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, admin, MESSAGE)
        [drafted] = await _requests(client, None)
    assert drafted["details"] is None
