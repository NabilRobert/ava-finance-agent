"""The email on an existing account (D74, D92): one per inbox, with an optional password.

- Email opens no account here (D92): a right code signs into the account its inbox is on,
  and an inbox on no account signs into nothing. Accounts start on Telegram or WhatsApp,
  or, while WEB_SIGNUP_ON is on, as a web sign-up (D94, email_signup.py).
- A signed-in person can add or change their email; the code proves the inbox, and an
  inbox that is already another account's is refused. Removing it removes the password
  too, unless the email is the account's only way in.
- A password, once set, signs in without a code. Five wrong ones in 15 minutes pause it
  until the window ends, and the page offers a code instead, so nobody is locked out. A
  right code clears the count.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.signin.email_address import email_key
from ava.signin.password_notices import queue_password_notice
from ava.signin.passwords import password_matches
from ava.signin.signin_notices import queue_signin_notice
from ava.signin.web_sessions import end_sessions, session_cut_off
from ava.signin.web_signin import SignedInPerson, signed_in_person

PASSWORD_TRIES = 5
PASSWORD_WINDOW = timedelta(minutes=15)


async def account_of(connection: AsyncConnection, address: str) -> uuid.UUID | None:
    """The account an inbox is on; None when it is on no account."""
    return await connection.scalar(
        select(account_emails.c.user_id).where(account_emails.c.email_key == email_key(address))
    )


async def sign_in_by_email(
    connection: AsyncConnection, address: str, now: datetime
) -> SignedInPerson | None:
    """Who a right code for `address` signs in: the account it's on, or None when it is on
    none, since email never opens an account (D92). Call it only after the code was spent,
    in the same transaction."""
    user_id = await account_of(connection, address)
    if user_id is None:
        return None
    await _clear_password_failures(connection, user_id)
    await queue_signin_notice(connection, user_id, now)
    return await signed_in_person(connection, user_id)


async def set_email(
    connection: AsyncConnection, user_id: uuid.UUID, address: str, now: datetime
) -> bool:
    """Adds or changes this person's verified email; False when the inbox is another
    account's. The password, if any, stays."""
    owner = await account_of(connection, address)
    if owner not in (None, user_id):
        return False
    values = {"email": address, "email_key": email_key(address), "verified_at": now}
    statement = insert(account_emails).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=[account_emails.c.user_id], set_=values)
    )
    return True


async def has_chat(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether the account has another way in than its email: Telegram or WhatsApp."""
    telegram = await connection.scalar(
        select(users.c.telegram_user_id).where(users.c.user_id == user_id)
    )
    if telegram is not None:
        return True
    whatsapp = await connection.scalar(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == user_id)
    )
    return whatsapp is not None


async def remove_email(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Deletes the account's email and its password; False if it had none."""
    removed = await connection.execute(
        delete(account_emails).where(account_emails.c.user_id == user_id)
    )
    return removed.rowcount == 1


async def set_password_hash(
    connection: AsyncConnection, user_id: uuid.UUID, password_hash: str, now: datetime
) -> bool:
    """Stores a new password hash; False when the person has no email to sign in with."""
    changed = await connection.execute(
        update(account_emails)
        .where(account_emails.c.user_id == user_id)
        .values(password_hash=password_hash, password_set_at=now, password_failures=0)
    )
    return changed.rowcount == 1


async def reset_password_by_email(
    connection: AsyncConnection, address: str, password_hash: str, now: datetime
) -> SignedInPerson | None:
    """Forgot password, after the inbox's code: the new password, every web session ended
    (as "sign out everywhere"), the pause lifted, and the person signed in. None for an
    inbox on no account, which was never sent a code."""
    user_id = await account_of(connection, address)
    if user_id is None:
        return None
    await set_password_hash(connection, user_id, password_hash, now)
    await end_sessions(connection, user_id, session_cut_off(now))
    await _clear_password_failures(connection, user_id)
    await queue_password_notice(connection, user_id, now)
    return await signed_in_person(connection, user_id)


async def sign_in_by_password(
    connection: AsyncConnection, address: str, password: str, now: datetime
) -> SignedInPerson | None:
    """The person a right password signs in, or None for a wrong password, a paused one or
    an unknown email: all three read the same and take the same time. A paused one is not
    told apart (bug 63), or six tries would show which emails have an account."""
    row = (
        await connection.execute(
            select(account_emails)
            .where(account_emails.c.email_key == email_key(address))
            .with_for_update()
        )
    ).one_or_none()
    if row is None:
        await password_matches(None, password)  # the same time as a wrong password
        return None
    if _is_paused(row.password_failures, row.password_window_started_at, now):
        await password_matches(None, password)  # the same time, and the right one won't do
        return None
    if not await password_matches(row.password_hash, password):
        await _count_wrong_password(connection, row.user_id, row.password_window_started_at, now)
        return None
    await _clear_password_failures(connection, row.user_id)
    await queue_signin_notice(connection, row.user_id, now)
    return await signed_in_person(connection, row.user_id)


def _window_is_open(started_at: datetime | None, now: datetime) -> bool:
    return started_at is not None and now < started_at + PASSWORD_WINDOW


def _is_paused(failures: int, started_at: datetime | None, now: datetime) -> bool:
    return failures >= PASSWORD_TRIES and _window_is_open(started_at, now)


async def _count_wrong_password(
    connection: AsyncConnection, user_id: uuid.UUID, started_at: datetime | None, now: datetime
) -> None:
    is_open = _window_is_open(started_at, now)
    await connection.execute(
        update(account_emails)
        .where(account_emails.c.user_id == user_id)
        .values(
            password_failures=account_emails.c.password_failures + 1 if is_open else 1,
            password_window_started_at=started_at if is_open else now,
        )
    )


async def _clear_password_failures(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(
        update(account_emails)
        .where(account_emails.c.user_id == user_id)
        .values(password_failures=0, password_window_started_at=None)
    )
