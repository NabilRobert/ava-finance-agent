"""Proses Yosan as stories (D33, 2026-12-08): who made a request (by name where it may
show), which save kept a draft, one person's requests, one request looked up by id with
its save, one category's stories, and each person's counts for the window."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import update

from ava.activity.category import everyone_shown
from ava.agreement.acceptance import record_acceptance
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel

from ...conftest import Databases
from ...support.activity_json import ActivityJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers


async def _named(databases: Databases, name: str, username: str) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(display_name=name, username=username)
        )
    return user_id


async def _accepted(databases: Databases, user_id: uuid.UUID, version: int) -> None:
    """Set after they wrote: nobody behind the newest agreement can write any more (D139)."""
    async with databases.owner.begin() as connection:
        await record_acceptance(
            connection, user_id, version, AgreementChannel.WEB, datetime.now(UTC)
        )


async def _saved_draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> tuple[str, str]:
    """A message read into a draft in the thread, then saved: the two requests' ids."""
    body = {"user_id": str(user_id), "text": text, "channel": "telegram"}
    draft = (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = (await client.post(path, json={"user_id": str(user_id)}, headers=headers())).json()
    return draft["request_id"], saved["request_id"]


async def _activity(client: httpx.AsyncClient, admin: uuid.UUID, **filters: str) -> ActivityJson:
    params = {"viewer_user_id": str(admin), **filters}
    response = await client.get("/v1/admin/activity", params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_saved_draft_points_at_the_save_that_kept_it(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    async with ava_client(databases.app) as client:
        drafted, saved = await _saved_draft(client, admin, "kopi 25rb")
        shown = await _activity(client, admin)
    by_id = {request["request_id"]: request for request in shown["requests"]}
    assert by_id[drafted]["details"]["confirm_request_id"] == saved
    assert by_id[drafted]["details"]["channel"] == "telegram"
    assert by_id[saved]["kind"] == "confirm"


async def test_the_admins_rows_show_a_name_and_id_and_others_a_tag(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    someone = await _named(databases, "Someone Else", "someone")
    async with ava_client(databases.app) as client:
        await _saved_draft(client, admin, "kopi 25rb")
        await _saved_draft(client, someone, "teh 5rb")
        shown = await _activity(client, admin)
    people = {request["who"]: request["person"] for request in shown["requests"]}
    assert people[admin.hex[:6]] == {
        "user_id": str(admin),
        "display_name": "Arthur Admin",
        "username": "arthur",
        "can_fix": True,
    }
    assert people[someone.hex[:6]] is None  # not on agreement v3: a tag only


async def test_one_persons_requests_only(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _saved_draft(client, admin, "kopi 25rb")
        await _saved_draft(client, someone, "teh 5rb")
        shown = await _activity(client, admin, user_id=str(someone))
    assert {request["who"] for request in shown["requests"]} == {someone.hex[:6]}


async def test_a_request_looked_up_by_id_brings_its_whole_story(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    async with ava_client(databases.app) as client:
        drafted, saved = await _saved_draft(client, admin, "kopi 25rb")
        await _saved_draft(client, admin, "teh 5rb")  # not part of this story
        shown = await _activity(client, admin, request_id=drafted, kind="ask")
    assert {request["request_id"] for request in shown["requests"]} == {drafted, saved}


async def test_each_person_is_counted_for_the_window(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    someone = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _saved_draft(client, admin, "kopi 25rb")
        await _saved_draft(client, admin, "teh 5rb")
        await _saved_draft(client, someone, "roti 10rb")
        shown = await _activity(client, admin)
    counts = {row["who"]: row for row in shown["people"]}
    assert (counts[admin.hex[:6]]["requests"], counts[admin.hex[:6]]["saved"]) == (4, 2)
    shown_admin = counts[admin.hex[:6]]["person"]
    assert shown_admin is not None and shown_admin["display_name"] == "Arthur Admin"
    assert counts[someone.hex[:6]]["person"] is None
    assert counts[someone.hex[:6]]["user_id"] == str(someone)  # anyone can be picked
    assert shown["people"][0]["who"] == admin.hex[:6]  # the most active first


async def test_one_categorys_stories_come_with_their_saves(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    async with ava_client(databases.app) as client:
        drafted, saved = await _saved_draft(client, admin, "kopi 25rb")
        await _saved_draft(client, admin, "bensin 50rb")  # Transport: not listed
        shown = await _activity(client, admin, category="Makan")
    assert {request["request_id"] for request in shown["requests"]} == {drafted, saved}


async def test_a_category_never_lists_someone_whose_requests_are_hidden(
    databases: Databases,
) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    someone = await add_person(databases.app)  # not on agreement v3
    async with ava_client(databases.app) as client:
        await _saved_draft(client, someone, "kopi 25rb")
        shown = await _activity(client, admin, category="Makan")
    assert shown["requests"] == []


async def test_a_category_lists_people_on_v3_but_not_those_on_v2(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    on_v3 = await add_person(databases.app)
    on_v2 = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        drafted, saved = await _saved_draft(client, on_v3, "kopi 25rb")
        await _saved_draft(client, on_v2, "kopi 30rb")
        await _accepted(databases, on_v3, 3)
        await _accepted(databases, on_v2, 2)
        shown = await _activity(client, admin, category="Makan")
    assert {request["request_id"] for request in shown["requests"]} == {drafted, saved}
    async with databases.owner.connect() as connection:
        assert await everyone_shown(connection, admin) == {admin, on_v3}


async def test_a_category_follows_a_change_made_before_saving(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    async with ava_client(databases.app) as client:
        body = {"user_id": str(admin), "text": "kopi 25rb", "channel": "telegram"}
        draft = (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()
        path = f"/v1/entries/drafts/{draft['draft_id']}"
        change = {"user_id": str(admin), "category": "Hiburan"}  # read as Makan
        assert (await client.patch(path, json=change, headers=headers())).status_code == 200
        await client.post(f"{path}/confirm", json={"user_id": str(admin)}, headers=headers())
        as_makan = await _activity(client, admin, category="Makan")
        as_hiburan = await _activity(client, admin, category="Hiburan")
    assert as_makan["requests"] == []
    assert draft["request_id"] in {request["request_id"] for request in as_hiburan["requests"]}


async def test_someone_on_v3_shows_in_full_but_never_by_name(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    on_v3 = await _named(databases, "Sari Sample", "sari")
    async with ava_client(databases.app) as client:
        await _saved_draft(client, on_v3, "kopi 25rb")
        await _accepted(databases, on_v3, 3)
        shown = await _activity(client, admin)
    person = next(row["person"] for row in shown["requests"] if row["person"])
    assert person["user_id"] == str(on_v3)
    assert (person["display_name"], person["username"]) == (None, None)  # names stay theirs
    assert "Sari" not in str(shown)


async def test_someone_on_v5_shows_by_name_and_username(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", "arthur")
    on_v5 = await _named(databases, "Budi Sample", "budi")
    async with ava_client(databases.app) as client:
        await _saved_draft(client, on_v5, "kopi 25rb")
        await _accepted(databases, on_v5, 5)  # its notice says the operator sees names (D48)
        shown = await _activity(client, admin)
    person = next(row["person"] for row in shown["requests"] if row["person"])
    assert (person["display_name"], person["username"]) == ("Budi Sample", "budi")
