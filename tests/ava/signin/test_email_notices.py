"""Email notices (bug 138b): an email added or changed is owed to a WhatsApp-only person
until their next reply, Telegram people get nothing kept, and "Not me" removes the email and
its password, ends every session and answers every security notice still owed."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import exists, select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin.email_notices import mark_email_notice_told, owed_email_notice
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.email_people import add_email_by_code
from ...support.whatsapp_people import connected_person, ready_person

INTRUDER = "intruder@example.com"
EARLIER = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)


async def _owed(databases: Databases, user_id: uuid.UUID) -> datetime | None:
    async with databases.app.connect() as connection:
        return await owed_email_notice(connection, user_id)


async def _add(databases: Databases, user_id: uuid.UUID) -> None:
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        added = await add_email_by_code(client, sender, user_id, INTRUDER)
    assert added.status_code == 200


async def test_an_email_added_is_owed_to_a_whatsapp_only_person(databases: Databases) -> None:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    await _add(databases, user_id)
    assert await _owed(databases, user_id) is not None


async def test_a_telegram_person_is_owed_nothing_since_telegram_told_them(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app)
    await _add(databases, user_id)
    assert await _owed(databases, user_id) is None


async def test_a_newer_change_since_the_notice_was_read_stays_owed(databases: Databases) -> None:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    await _add(databases, user_id)
    read = await _owed(databases, user_id)
    assert read is not None
    async with databases.owner.begin() as connection:
        later = datetime.now(UTC)
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(email_notice_due_at=later)
        )
    async with databases.app.begin() as connection:
        await mark_email_notice_told(connection, user_id, read)
    assert await _owed(databases, user_id) == later


async def test_not_me_removes_the_email_and_its_password_and_every_notice(
    databases: Databases,
) -> None:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    await _add(databases, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(password_notice_due_at=EARLIER, signin_notice_due_at=EARLIER)
        )
    async with ava_client(databases.app) as client:
        answer = await client.post(f"/v1/people/{user_id}/email/not-me", headers=headers())
    assert answer.status_code == 200
    has_email = exists().where(account_emails.c.user_id == user_id)
    notices = select(
        users.c.sessions_valid_after,
        users.c.email_notice_due_at,
        users.c.password_notice_due_at,
        users.c.signin_notice_due_at,
    ).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        assert not await connection.scalar(select(has_email))
        row = (await connection.execute(notices)).one()
    assert row.sessions_valid_after is not None
    assert (row.email_notice_due_at, row.password_notice_due_at, row.signin_notice_due_at) == (
        None,
        None,
        None,
    )


async def test_not_me_for_nobody_is_not_found(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.post(f"/v1/people/{uuid.uuid4()}/email/not-me", headers=headers())
    assert answer.status_code == 404
