"""Email sign-ups that never connect a chat are deleted after 7 days (plan Q13), by the
daily purge; nobody else is touched (bug 66: not an approved person, not a WhatsApp chat)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.deletion.retention import purge_expired
from ava.deletion.unconnected import UNCONNECTED_LIFETIME
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from tests.conftest import Databases
from tests.support.ava_client import add_person

NOW = datetime(2026, 12, 19, 9, tzinfo=UTC)
LONG_AGO = NOW - UNCONNECTED_LIFETIME - timedelta(hours=1)


async def _email_account(
    databases: Databases, opened: datetime, telegram_user_id: int | None = None
) -> uuid.UUID:
    user_id = uuid.uuid4()
    email = f"{user_id.hex[:8]}@example.com"
    async with databases.app.begin() as connection:
        await connection.execute(
            users.insert().values(
                user_id=user_id,
                created_at=opened,
                telegram_user_id=telegram_user_id,
                approval_status=ApprovalStatus.PENDING,  # as an email sign-up starts
            )
        )
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=email, email_key=email, verified_at=opened
            )
        )
    return user_id


async def _accepted(databases: Databases, user_id: uuid.UUID, when: datetime) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            agreement_acceptances.insert().values(
                user_id=user_id, version=1, channel=AgreementChannel.WEB, accepted_at=when
            )
        )


async def _still_there(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.app.connect() as connection:
        found = await connection.scalar(select(users.c.user_id).where(users.c.user_id == user_id))
    return found is not None


async def test_an_email_account_unconnected_for_7_days_is_deleted(databases: Databases) -> None:
    user_id = await _email_account(databases, LONG_AGO)
    result = await purge_expired(databases.owner, NOW)
    assert result.sign_ups.unconnected_accounts == 1
    assert not await _still_there(databases, user_id)


async def test_a_recent_email_account_is_kept(databases: Databases) -> None:
    user_id = await _email_account(databases, NOW - timedelta(days=6))
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)


async def test_accepting_again_restarts_the_7_days(databases: Databases) -> None:
    user_id = await _email_account(databases, LONG_AGO)
    await _accepted(databases, user_id, NOW - timedelta(days=1))
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)


async def test_a_connected_email_account_is_kept(databases: Databases) -> None:
    user_id = await _email_account(databases, LONG_AGO, telegram_user_id=6161)
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)


async def test_a_person_with_no_email_and_no_telegram_is_kept(databases: Databases) -> None:
    """People from before Telegram sign-in (migration 0007) may have neither."""
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await connection.execute(
            users.update().where(users.c.user_id == user_id).values(created_at=LONG_AGO)
        )
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)


async def test_an_approved_person_with_an_email_and_no_telegram_is_kept(
    databases: Databases,
) -> None:
    user_id = await _email_account(databases, LONG_AGO)
    async with databases.app.begin() as connection:
        await connection.execute(
            users.update()
            .where(users.c.user_id == user_id)
            .values(approval_status=ApprovalStatus.APPROVED)
        )
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)


async def test_an_email_account_whose_chat_is_whatsapp_is_kept(databases: Databases) -> None:
    user_id = await _email_account(databases, LONG_AGO)
    async with databases.app.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=user_id, whatsapp_id="123@lid", connected_at=LONG_AGO
            )
        )
    await purge_expired(databases.owner, NOW)
    assert await _still_there(databases, user_id)
