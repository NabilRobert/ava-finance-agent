"""Opening an account by email on the web (D94), only while WEB_SIGNUP_ON is on.

The emailed code proves the inbox; nothing is kept until the newcomer accepts the
agreement, as with a Telegram newcomer (D35). Accepting opens the account in one
transaction: a pending person, the verified email, the acceptance of the version they
were shown, and the email clause it contains (`email_terms.NOTICE_VERSION`). The account
stays pending until it connects a chat (Telegram today, D73), and one that never does is
deleted after 7 days (ava/deletion/unconnected.py).

An inbox that is on an account by the time they accept (another tab accepted first) signs
into that account instead, as a right code does: the code proved the inbox, and one inbox
is one account. But only an account opened since the proof, and not signed out everywhere
since (bug 85): otherwise a copied newcomer cookie would sign in again for its 30 minutes,
after "sign out everywhere". Anything else answers like a used code, and a new code signs
in the usual way.

Only the request that opened the account is told so (`SignedUp.is_new_account`), and only
it sends the welcome email (D99): a retried or double-clicked accept finds the account
open already and takes the other tab's path, so the email goes once.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.agreement.acceptance import record_acceptance
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.signin.email_accounts import account_of
from ava.signin.email_address import email_key
from ava.signin.email_terms import NOTICE_VERSION, accept_email_terms
from ava.signin.web_signin import SignedInPerson, signed_in_person


@dataclass(frozen=True)
class SignedUp:
    """Who accepting signed in, and whether this request opened their account."""

    person: SignedInPerson
    is_new_account: bool  # False: another tab or a retry opened it first


@dataclass(frozen=True)
class EmailSignUp:
    """A newcomer accepting the agreement with an inbox their code proved."""

    address: str  # checked and trimmed, as the code was sent to it
    agreement_version: int  # the version they were shown, already checked to be current
    language: Language  # the page's language, kept as the account's
    proven_at: datetime  # when the code proved the inbox, from the web's newcomer session


async def _open_pending_account(
    connection: AsyncConnection, sign_up: EmailSignUp, now: datetime
) -> uuid.UUID | None:
    """A new pending person with this email; None if the inbox got an account meanwhile.
    Both rows go in under a savepoint that a lost race rolls back, so no half-made person
    is left: Ava's own login can't delete a person (D38)."""
    user_id = uuid.uuid4()
    savepoint = await connection.begin_nested()
    await connection.execute(
        insert(users).values(
            user_id=user_id,
            approval_status=ApprovalStatus.PENDING,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
            language=sign_up.language,
        )
    )
    added = await connection.scalar(
        insert(account_emails)
        .values(
            user_id=user_id,
            email=sign_up.address,
            email_key=email_key(sign_up.address),
            verified_at=now,
        )
        .on_conflict_do_nothing(index_elements=[account_emails.c.email_key])
        .returning(account_emails.c.user_id)
    )
    if added is None:
        await savepoint.rollback()
    else:
        await savepoint.commit()
    return added


async def _is_fresh_since(
    connection: AsyncConnection, user_id: uuid.UUID, proven_at: datetime
) -> bool:
    """Whether the account was opened at or after the proof and nobody signed it out
    everywhere since: only then may the proof sign into it."""
    row = (
        await connection.execute(
            select(users.c.created_at, users.c.sessions_valid_after).where(
                users.c.user_id == user_id
            )
        )
    ).one_or_none()
    if row is None or row.created_at < proven_at:
        return False
    return row.sessions_valid_after is None or row.sessions_valid_after <= proven_at


async def _signed_up(
    connection: AsyncConnection, user_id: uuid.UUID, *, is_new_account: bool
) -> SignedUp | None:
    """The person signing in, or None if they were deleted in the same moment."""
    person = await signed_in_person(connection, user_id)
    return None if person is None else SignedUp(person, is_new_account)


async def sign_up_by_email(
    connection: AsyncConnection, sign_up: EmailSignUp, now: datetime
) -> SignedUp | None:
    """Who accepting signs in: the new pending account, or the one another tab opened since
    the proof. None when the inbox's account is older than the proof, was signed out
    everywhere since it (bug 85), or was deleted in the same moment."""
    user_id = await _open_pending_account(connection, sign_up, now)
    if user_id is None:  # another tab accepted first
        user_id = await account_of(connection, sign_up.address)
        if user_id is None or not await _is_fresh_since(connection, user_id, sign_up.proven_at):
            return None
        return await _signed_up(connection, user_id, is_new_account=False)
    await record_acceptance(
        connection, user_id, sign_up.agreement_version, AgreementChannel.WEB, now
    )
    await accept_email_terms(connection, user_id, NOTICE_VERSION, now)
    return await _signed_up(connection, user_id, is_new_account=True)
