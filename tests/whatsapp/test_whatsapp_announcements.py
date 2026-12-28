"""A WhatsApp-only person hears the admin's big announcement with their next reply (D142):
once, the title in bold as on Telegram; never when they have Telegram, where the bot tells
them; and not after it was taken down."""

import uuid
from datetime import UTC, datetime

from ava.bell.announcement_rows import AnnouncementText, AnnouncementTexts
from ava.bell.drafts import DraftChoice, create_draft
from ava.bell.publishing import publish, take_down
from ava.bell.vocabulary import AnnouncementKind

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

SAID = "*Pemeliharaan malam ini*\n\nYosan istirahat 30 menit."


async def _published(databases: Databases, admin_id: uuid.UUID) -> uuid.UUID:
    texts = AnnouncementTexts(
        id=AnnouncementText("Pemeliharaan malam ini", "Yosan istirahat 30 menit."), en=None, ja=None
    )
    choice = DraftChoice(kind=AnnouncementKind.BIG, texts=texts, ends_at=None)
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        draft = await create_draft(connection, choice, admin_id, now)
        await publish(connection, draft.announcement_id, draft.updated_at, now, is_plans_on=True)
    return draft.announcement_id


async def test_the_next_reply_tells_the_announcement_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await _published(databases, user_id)
    async with talk(databases.app) as chat:
        first, second = await chat.say(lid, "bantuan"), await chat.say(lid, "bantuan")
    assert (SAID in first, SAID in second) == (True, False)


async def test_someone_on_telegram_hears_it_there_not_here(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    await _published(databases, user_id)
    async with talk(databases.app) as chat:
        replies = await chat.say(lid, "bantuan")
    assert SAID not in replies


async def test_a_taken_down_one_isnt_told(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    announcement_id = await _published(databases, user_id)
    async with databases.app.begin() as connection:
        await take_down(connection, announcement_id, datetime.now(UTC))
    async with talk(databases.app) as chat:
        replies = await chat.say(lid, "bantuan")
    assert SAID not in replies
