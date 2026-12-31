"""An announcement's chat messages (D142): claimed once each before sending, given back
only when Telegram refused, in the reader's language or its fallback, never to someone no
longer owed or after a take-down; new people's bells start
when they joined, except for a maintenance still running; old deliveries are purged."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from ava.bell.deliveries import telegram_due, whatsapp_owed
from ava.bell.retention import DELIVERY_RETENTION, forget_old_deliveries
from ava.bell.telegram_claims import claim
from ava.content.bell_tables import announcement_deliveries, announcements
from ava.content.tables import users

from ...conftest import Databases
from ...support.announcements import ANNOUNCEMENTS, freeze, owed_person, published, written
from ...support.ava_client import admin_headers, headers
from ...support.payments import STARTS_ON, paying_ava


async def _publish(databases: Databases, admin: uuid.UUID, body: dict[str, object]) -> uuid.UUID:
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, body)
    return uuid.UUID(shown["announcement_id"])


async def test_telegram_gets_each_person_once_after_being_claimed(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        due = await telegram_due(connection, now, starts_on=STARTS_ON)
        first = await claim(connection, announcement_id, admin, now, starts_on=STARTS_ON)
        second = await claim(connection, announcement_id, admin, now, starts_on=STARTS_ON)
        due_after = await telegram_due(connection, now, starts_on=STARTS_ON)
    assert [item.user_id for item in due] == [admin]
    assert (first, second, due_after) == (True, False, [])


async def test_someone_frozen_since_publishing_cant_be_claimed(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    await freeze(databases, admin)
    async with databases.app.begin() as connection:
        is_claimed = await claim(
            connection, announcement_id, admin, datetime.now(UTC), starts_on=STARTS_ON
        )
    assert is_claimed is False


async def test_someone_deleted_since_publishing_cant_be_claimed(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    now, nobody = datetime.now(UTC), uuid.uuid4()
    async with databases.app.begin() as connection:
        is_claimed = await claim(connection, announcement_id, nobody, now, starts_on=STARTS_ON)
    assert is_claimed is False


@pytest.mark.usefixtures("japanese_on")
async def test_a_reader_gets_their_language_or_the_fallback(databases: Databases) -> None:
    admin = await owed_person(databases, language="ja")
    english_reader = await owed_person(databases, language="en")
    await _publish(databases, admin, written("big", english=True))
    async with databases.app.begin() as connection:
        due = {
            item.user_id: item
            for item in await telegram_due(connection, datetime.now(UTC), starts_on=STARTS_ON)
        }
    assert (due[admin].language, due[admin].text.title) == ("ja", "New feature")
    assert due[english_reader].text.title == "New feature"


async def test_someone_frozen_since_publishing_is_not_sent_it(databases: Databases) -> None:
    admin, frozen = await owed_person(databases), await owed_person(databases)
    await _publish(databases, admin, written("big"))
    await freeze(databases, frozen)
    async with databases.app.begin() as connection:
        due = await telegram_due(connection, datetime.now(UTC), starts_on=STARTS_ON)
    assert [item.user_id for item in due] == [admin]


async def test_a_taken_down_one_sends_no_more(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    async with paying_ava(databases) as ava:
        await ava.post(f"{ANNOUNCEMENTS}/{announcement_id}/take-down", headers=admin_headers())
    async with databases.app.begin() as connection:
        assert await telegram_due(connection, datetime.now(UTC), starts_on=STARTS_ON) == []


async def test_whatsapp_holds_it_for_the_persons_next_reply(databases: Databases) -> None:
    admin = await owed_person(databases)
    on_whatsapp = await owed_person(databases, "whatsapp")
    await _publish(databases, admin, written("big"))
    async with databases.app.begin() as connection:
        owed = await whatsapp_owed(connection, on_whatsapp, datetime.now(UTC), starts_on=STARTS_ON)
        on_telegram = await whatsapp_owed(connection, admin, datetime.now(UTC), starts_on=STARTS_ON)
    assert [item.text.title for item in owed] == ["Fitur baru"]
    assert on_telegram == []


async def test_someone_who_joined_later_doesnt_meet_old_announcements(
    databases: Databases,
) -> None:
    admin = await owed_person(databases)
    later = datetime.now(UTC) + timedelta(hours=2)
    await _publish(databases, admin, written("small"))
    await _publish(databases, admin, written("maintenance", ends_at=later))
    newcomer = await owed_person(databases)
    async with databases.owner.begin() as connection:
        joined = update(users).where(users.c.user_id == newcomer)
        await connection.execute(joined.values(created_at=datetime.now(UTC) + timedelta(minutes=1)))
    async with paying_ava(databases) as ava:
        bell = (await ava.get(f"/v1/people/{newcomer}/bell", headers=headers())).json()
    assert [item["kind"] for item in bell["announcements"]] == ["maintenance"]
    assert (bell["announcements"][0]["is_read"], bell["unread"]) == (False, 1)


async def test_opening_the_bell_marks_announcements_read(databases: Databases) -> None:
    admin = await owed_person(databases)
    await _publish(databases, admin, written("small"))
    async with paying_ava(databases) as ava:
        path = f"/v1/people/{admin}/bell"
        newest = (await ava.get(path, headers=headers())).json()["announcements"][0]
        await ava.post(f"{path}/seen", json={"up_to": newest["published_at"]}, headers=headers())
        bell = (await ava.get(path, headers=headers())).json()
    assert (bell["announcements"][0]["is_read"], bell["unread"]) == (True, 0)


async def test_a_maintenance_one_leaves_the_bell_when_it_ends(databases: Databases) -> None:
    admin = await owed_person(databases)
    soon = datetime.now(UTC) + timedelta(hours=1)
    await _publish(databases, admin, written("maintenance", ends_at=soon))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(announcements).values(ends_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    async with paying_ava(databases) as ava:
        bell = (await ava.get(f"/v1/people/{admin}/bell", headers=headers())).json()
        listed = (await ava.get(ANNOUNCEMENTS, headers=admin_headers())).json()
    assert bell["announcements"] == []
    assert listed["items"][0]["state"] == "ended"


async def test_deliveries_go_a_year_after_their_announcement(databases: Databases) -> None:
    admin = await owed_person(databases)
    old_id = await _publish(databases, admin, written("big"))
    new_id = await _publish(databases, admin, written("big"))
    long_ago = datetime.now(UTC) - DELIVERY_RETENTION - timedelta(days=1)
    async with databases.owner.begin() as connection:
        at_old = update(announcements).where(announcements.c.announcement_id == old_id)
        await connection.execute(at_old.values(published_at=long_ago))
    async with databases.owner.begin() as connection:  # `ava purge` runs as the owner
        removed = await forget_old_deliveries(connection, datetime.now(UTC))
        kept = await connection.scalars(select(announcement_deliveries.c.announcement_id))
    assert (removed, list(kept)) == (1, [new_id])


async def _outcome(databases: Databases, announcement_id: uuid.UUID) -> str | None:
    async with databases.app.connect() as connection:
        return await connection.scalar(
            select(announcement_deliveries.c.outcome).where(
                announcement_deliveries.c.announcement_id == announcement_id
            )
        )


async def test_the_bot_claims_what_is_due_and_it_is_due_no_more(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    body = {"announcement_id": str(announcement_id), "user_id": str(admin)}
    async with paying_ava(databases) as ava:
        due = (await ava.get("/v1/announcements/telegram", headers=headers())).json()
        first = await ava.post("/v1/announcements/claim", json=body, headers=headers())
        second = await ava.post("/v1/announcements/claim", json=body, headers=headers())
        due_after = (await ava.get("/v1/announcements/telegram", headers=headers())).json()
    assert [(item["user_id"], item["title"]) for item in due] == [(str(admin), "Fitur baru")]
    assert (first.json(), second.json(), due_after) == (
        {"is_claimed": True},
        {"is_claimed": False},
        [],
    )
    assert await _outcome(databases, announcement_id) == "sent"


async def test_a_refused_message_given_back_is_due_again(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    body = {"announcement_id": str(announcement_id), "user_id": str(admin)}
    async with paying_ava(databases) as ava:
        await ava.post("/v1/announcements/claim", json=body, headers=headers())
        given = await ava.post("/v1/announcements/give-back", json=body, headers=headers())
        due = (await ava.get("/v1/announcements/telegram", headers=headers())).json()
    assert given.json() == {"status": "given_back", "is_changed": True}
    assert [item["user_id"] for item in due] == [str(admin)]


async def test_a_claimed_chat_gone_for_good_counts_as_gone(databases: Databases) -> None:
    admin = await owed_person(databases)
    announcement_id = await _publish(databases, admin, written("big"))
    body = {"announcement_id": str(announcement_id), "user_id": str(admin)}
    async with paying_ava(databases) as ava:
        unclaimed = await ava.post("/v1/announcements/gone", json=body, headers=headers())
        await ava.post("/v1/announcements/claim", json=body, headers=headers())
        marked = await ava.post("/v1/announcements/gone", json=body, headers=headers())
        due = (await ava.get("/v1/announcements/telegram", headers=headers())).json()
    assert unclaimed.json() == {"status": "gone", "is_changed": False}
    assert (marked.json(), due) == ({"status": "gone", "is_changed": True}, [])
    assert await _outcome(databases, announcement_id) == "gone"
