"""An email added or changed on the web is told to a WhatsApp-only person with their next
reply, and "bukan saya" removes it with its password and signs every browser out (bug
138b). With several notices open, it does the strongest and says what it did."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import exists, select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from bot.signin_lines import signin_lines_in
from whatsapp.lines import LINES

from ..conftest import Databases
from ..support.whatsapp_people import add_email, connected_person
from ..support.whatsapp_talk import talk

ID = LINES["id"]
NOTHING_WAITING = ID.not_me_unasked.format(web="web")
EMAIL_TOLD = ID.email_changed.format(not_me="bukan saya")
EMAIL_UNDONE = signin_lines_in("id").email_undone
OWED_AT = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)


async def _owed(databases: Databases, user_id: uuid.UUID, values: dict[str, object]) -> None:
    await add_email(databases.app, user_id, "intruder@example.com")
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(values))


async def _email_and_sessions(databases: Databases, user_id: uuid.UUID) -> tuple[bool, bool]:
    has_email = exists().where(account_emails.c.user_id == user_id)
    ended = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return bool(await connection.scalar(select(has_email))), (
            await connection.scalar(ended) is not None
        )


async def test_the_next_reply_tells_of_the_email_and_bukan_saya_removes_it(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await _owed(databases, user_id, {"email_notice_due_at": OWED_AT})
    async with talk(databases.app) as chat:
        told = await chat.say(lid, "bantuan")
        answered = await chat.say(lid, "bukan saya")
        after = await chat.say(lid, "bantuan")
    assert EMAIL_TOLD in told
    assert answered == [EMAIL_UNDONE]
    assert EMAIL_TOLD not in after
    assert await _email_and_sessions(databases, user_id) == (False, True)


async def test_with_every_notice_open_bukan_saya_does_the_strongest(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    owed: dict[str, object] = {
        "email_notice_due_at": OWED_AT,
        "password_notice_due_at": OWED_AT,
        "signin_notice_due_at": OWED_AT,
        "time_zone": "Asia/Jakarta",
    }
    await _owed(databases, user_id, owed)
    async with talk(databases.app) as chat:
        told = await chat.say(lid, "bantuan")
        answered = await chat.say(lid, "bukan saya")
        again = await chat.say(lid, "bukan saya")
    password_told = ID.sign_in_changed.format(not_me="bukan saya")
    assert told.index(EMAIL_TOLD) < told.index(password_told)  # the strongest comes first
    assert answered == [EMAIL_UNDONE]
    assert again == [NOTHING_WAITING]  # one answer closed them all
    assert await _email_and_sessions(databases, user_id) == (False, True)


async def test_someone_with_telegram_hears_of_it_there_not_here(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=5151)
    await _owed(databases, user_id, {"email_notice_due_at": OWED_AT})
    async with talk(databases.app) as chat:
        replies = await chat.say(lid, "bantuan")
    assert EMAIL_TOLD not in replies
