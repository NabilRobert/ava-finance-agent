"""Asking for a Yosan username in the chats (src/ava/people/username_notices.py, D144): only
someone let in, done with the setup, past v11 and without one; on one channel; again a week
after; and never once they have one."""

import random
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import update

from ava.agreement import USERNAMES_ASKED_FROM_VERSION
from ava.content.tables import pending_deletions, users
from ava.metadata.vocabulary import OwnerKind
from ava.people.username_notices import ASK_AGAIN_AFTER, owed_on_whatsapp
from ava_client.whatsapp_notices import WhatsAppNoticesJson

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.payments import accept

NOW = datetime.now(UTC)


async def _set_row(databases: Databases, user_id: uuid.UUID, **values: object) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(values))


async def _ready(databases: Databases, *, on_telegram: bool = True) -> uuid.UUID:
    """Let in, set up and past v11, with no username: owed the question."""
    user_id = await add_person(databases.app)
    telegram = random.randint(10**9, 2 * 10**9) if on_telegram else None
    await _set_row(databases, user_id, setup_done_at=NOW, telegram_user_id=telegram)
    await accept(databases, user_id, USERNAMES_ASKED_FROM_VERSION)
    return user_id


async def _asked_on_telegram(client: httpx.AsyncClient) -> dict[str, dict[str, object]]:
    owed = (await client.get("/v1/username-notices/telegram", headers=headers())).json()
    return {each["user_id"]: each for each in owed}


async def _whatsapp(client: httpx.AsyncClient, user_id: uuid.UUID) -> WhatsAppNoticesJson:
    path = f"/v1/people/{user_id}/whatsapp/notices"
    return (await client.get(path, headers=headers())).json()


async def test_someone_ready_without_a_username_is_asked_on_telegram(databases: Databases) -> None:
    user_id = await _ready(databases)
    async with ava_client(databases.app) as client:
        owed = await _asked_on_telegram(client)
    assert str(owed[str(user_id)]["suggestion"]).startswith("orang")
    assert owed[str(user_id)]["is_reminder"] is False


async def test_nobody_who_has_one_is_frozen_leaving_or_mid_setup_is_asked(
    databases: Databases,
) -> None:
    named, frozen, leaving, setting_up = [await _ready(databases) for _ in range(4)]
    await _set_row(databases, named, yosan_username=f"n{uuid.uuid4().hex[:12]}")
    await _set_row(databases, frozen, frozen_at=NOW)
    await _set_row(databases, setting_up, setup_done_at=None)
    async with databases.owner.begin() as connection:
        await connection.execute(
            pending_deletions.insert().values(
                owner_kind=OwnerKind.USER,
                owner_id=leaving,
                requested_at=NOW,
                delete_after=NOW + timedelta(days=7),
            )
        )
    async with ava_client(databases.app) as client:
        owed = await _asked_on_telegram(client)
    assert {str(each) for each in (named, frozen, leaving, setting_up)} & owed.keys() == set()


async def test_someone_still_owing_v11_is_not_asked(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _set_row(databases, user_id, setup_done_at=NOW, telegram_user_id=random.randint(1, 10**9))
    await accept(databases, user_id, USERNAMES_ASKED_FROM_VERSION - 1)
    async with ava_client(databases.app) as client:
        assert str(user_id) not in await _asked_on_telegram(client)


async def test_once_asked_they_are_reminded_only_a_week_later(databases: Databases) -> None:
    user_id = await _ready(databases)
    async with ava_client(databases.app) as client:
        await client.post(
            "/v1/username-notices/asked", json={"user_id": str(user_id)}, headers=headers()
        )
        is_asked_at_once = str(user_id) in await _asked_on_telegram(client)
        await _set_row(databases, user_id, username_asked_at=NOW - ASK_AGAIN_AFTER)
        a_week_on = (await _asked_on_telegram(client))[str(user_id)]
    assert (is_asked_at_once, a_week_on["is_reminder"]) == (False, True)


async def test_whatsapp_only_people_are_asked_with_their_next_reply_and_marked(
    databases: Databases,
) -> None:
    user_id = await _ready(databases, on_telegram=False)
    async with ava_client(databases.app) as client:
        is_on_telegram = str(user_id) in await _asked_on_telegram(client)
        due = await _whatsapp(client, user_id)
        await client.post(
            f"/v1/people/{user_id}/whatsapp/notices/told", json=due["told"], headers=headers()
        )
        after = await _whatsapp(client, user_id)
    assert is_on_telegram is False
    question = due["username"]
    assert question is not None and question["is_reminder"] is False
    assert question["suggestion"].startswith("orang")
    assert after["username"] is None


async def test_someone_with_telegram_is_never_asked_on_whatsapp_too(databases: Databases) -> None:
    user_id = await _ready(databases)
    async with ava_client(databases.app) as client:
        due = await _whatsapp(client, user_id)
    assert due["username"] is None


async def test_the_whatsapp_question_is_never_owed_to_someone_on_telegram(
    databases: Databases,
) -> None:
    user_id = await _ready(databases)
    async with databases.app.connect() as connection:
        assert await owed_on_whatsapp(connection, user_id, NOW, starts_on=None) is None
