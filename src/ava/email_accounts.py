"""Accounts reached by email (D73, D74): one per inbox, opened by a code, with an optional password.

- A right code for an inbox nobody has opens a new account, `pending` until it accepts the
  agreement and connects a chat (D78). A right code for a known inbox signs into that
  account, so a web sign-up with an email already on a Telegram account lands in it: no
  duplicates and no merging.
- A signed-in person can add or change their email; the code proves the inbox, and an
  inbox that is already another account's is refused.
- A password, once set, signs in without a code. Five wrong ones in 15 minutes pause it
  until the window ends, and the page offers a code instead, so nobody is locked out. A
  right code clears the count.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.approvals import DEFAULT_TIME_ZONE
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.email_address import email_key
from ava.metadata.vocabulary import ApprovalStatus
from ava.passwords import password_matches
from ava.web_signin import SignedInPerson, signed_in_person

PASSWORD_TRIES = 5
PASSWORD_WINDOW = timedelta(minutes=15)


@dataclass(frozen=True)
class EmailSignIn:
    person: SignedInPerson
    is_new: bool  # the code opened this account just now


async def _account_of(connection: AsyncConnection, address: str) -> uuid.UUID | None:
    return await connection.scalar(
        select(account_emails.c.user_id).where(account_emails.c.email_key == email_key(address))
    )


async def _open_account(
    connection: AsyncConnection, address: str, language: str, now: datetime
) -> uuid.UUID | None:
    """A new pending account for `address`; None if the inbox was opened meanwhile."""
    user_id = uuid.uuid4()
    await connection.execute(
        insert(users).values(
            user_id=user_id,
            approval_status=ApprovalStatus.PENDING,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
            language=language,
        )
    )
    added = await connection.scalar(
        insert(account_emails)
        .values(user_id=user_id, email=address, email_key=email_key(address), verified_at=now)
        .on_conflict_do_nothing(index_elements=[account_emails.c.email_key])
        .returning(account_emails.c.user_id)
    )
    return added


async def sign_in_by_email(
    connection: AsyncConnection, address: str, language: str, now: datetime
) -> EmailSignIn:
    """Who a right code for `address` signs in: its account, or a new one. Call it only
    after the code was spent, in the same transaction."""
    user_id = await _account_of(connection, address)
    is_new = user_id is None
    if user_id is None:
        user_id = await _open_account(connection, address, language, now)
    if user_id is None:  # two codes for one new inbox, spent at once: the other one won
        raise LookupError("the inbox was opened by another sign-in at the same moment")
    await _clear_password_failures(connection, user_id)
    person = await signed_in_person(connection, user_id)
    if person is None:
        raise LookupError(f"account {user_id} vanished while signing in")
    return EmailSignIn(person, is_new)


async def set_email(
    connection: AsyncConnection, user_id: uuid.UUID, address: str, now: datetime
) -> bool:
    """Adds or changes this person's verified email; False when the inbox is another
    account's. The password, if any, stays."""
    owner = await _account_of(connection, address)
    if owner not in (None, user_id):
        return False
    values = {"email": address, "email_key": email_key(address), "verified_at": now}
    statement = insert(account_emails).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=[account_emails.c.user_id], set_=values)
    )
    return True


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
