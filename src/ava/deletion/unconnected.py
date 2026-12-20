"""Email sign-ups that never connected a chat are deleted after 7 days (plan Q13).

An email account waits, pending, until its owner connects a Telegram chat (D73); only then
is the admin told (D23). One that never connects would keep an email address forever, so
the daily purge (`ava purge`, ava/deletion/retention.py) deletes it 7 days after it was opened or
last accepted the agreement, whichever is later. Signing in again inside the 7 days
resumes at "Connect Telegram". The agreement's email clause says so.

Only pending accounts with an email and no chat (no Telegram, no WhatsApp) are touched.
People from before Telegram sign-in (migration 0007) may have neither, and an approved
person whose only chat is WhatsApp has no Telegram id: neither is ever deleted here (bug 66:
the purge once checked only for Telegram). Every table that
points at a person cascades, so the email, the password hash and any acceptance go too.
"""

from datetime import datetime, timedelta

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import ApprovalStatus

UNCONNECTED_LIFETIME = timedelta(days=7)


async def forget_unconnected_accounts(connection: AsyncConnection, now: datetime) -> int:
    """Deletes pending email accounts with no chat, untouched for 7 days; returns how many."""
    cut_off = now - UNCONNECTED_LIFETIME
    has_email = exists(
        select(account_emails.c.user_id).where(account_emails.c.user_id == users.c.user_id)
    )
    has_whatsapp = exists(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == users.c.user_id)
    )
    accepted_lately = exists(
        select(agreement_acceptances.c.user_id).where(
            agreement_acceptances.c.user_id == users.c.user_id,
            agreement_acceptances.c.accepted_at >= cut_off,
        )
    )
    deleted = await connection.execute(
        delete(users).where(
            users.c.approval_status == ApprovalStatus.PENDING,
            users.c.telegram_user_id.is_(None),
            users.c.created_at < cut_off,
            has_email,
            ~has_whatsapp,
            ~accepted_lately,
        )
    )
    return deleted.rowcount
