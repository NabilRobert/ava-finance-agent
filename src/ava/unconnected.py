"""Email sign-ups that never connected Telegram are deleted after 7 days (plan Q13).

An email account waits, pending, until its owner connects a Telegram chat (D73); only then
is the admin told (D23). One that never connects would keep an email address forever, so
the daily purge (`ava purge`, ava/retention.py) deletes it 7 days after it was opened or
last accepted the agreement, whichever is later. Signing in again inside the 7 days
resumes at "Connect Telegram". The agreement's email clause says so.

Only accounts with an email and no Telegram are touched: people from before Telegram
sign-in (migration 0007) may have neither, and are never deleted here. Every table that
points at a person cascades, so the email, the password hash and any acceptance go too.
"""

from datetime import datetime, timedelta

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users

UNCONNECTED_LIFETIME = timedelta(days=7)


async def forget_unconnected_accounts(connection: AsyncConnection, now: datetime) -> int:
    """Deletes email accounts with no Telegram, untouched for 7 days; returns how many."""
    cut_off = now - UNCONNECTED_LIFETIME
    has_email = exists(
        select(account_emails.c.user_id).where(account_emails.c.user_id == users.c.user_id)
    )
    accepted_lately = exists(
        select(agreement_acceptances.c.user_id).where(
            agreement_acceptances.c.user_id == users.c.user_id,
            agreement_acceptances.c.accepted_at >= cut_off,
        )
    )
    deleted = await connection.execute(
        delete(users).where(
            users.c.telegram_user_id.is_(None),
            users.c.created_at < cut_off,
            has_email,
            ~accepted_lately,
        )
    )
    return deleted.rowcount
