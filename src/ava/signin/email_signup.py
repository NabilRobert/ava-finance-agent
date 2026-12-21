"""Opening an account by email on the web (D94), only while WEB_SIGNUP_ON is on.

The emailed code proves the inbox; nothing is kept until the newcomer accepts the
agreement, as with a Telegram newcomer (D35). Accepting opens the account in one
transaction: a pending person, the verified email, the acceptance of the version they
were shown, and the email clause it contains (`email_terms.NOTICE_VERSION`). The account
stays pending until it connects a chat (Telegram today, D73), and one that never does is
deleted after 7 days (ava/deletion/unconnected.py).

An inbox that is on an account by the time they accept (another tab, or an account that
added this email meanwhile) signs into that account instead, as a right code does: the
code proved the inbox, and one inbox is one account.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import Language
from ava.agreement.acceptance import record_acceptance
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from ava.people.approvals import DEFAULT_TIME_ZONE
from ava.signin.email_accounts import account_of
from ava.signin.email_address import email_key
from ava.signin.email_terms import NOTICE_VERSION, accept_email_terms
from ava.signin.web_signin import SignedInPerson, signed_in_person


@dataclass(frozen=True)
class EmailSignUp:
    """A newcomer accepting the agreement with an inbox their code proved."""

    address: str  # checked and trimmed, as the code was sent to it
    agreement_version: int  # the version they were shown, already checked to be current
    language: Language  # the page's language, kept as the account's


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


async def sign_up_by_email(
    connection: AsyncConnection, sign_up: EmailSignUp, now: datetime
) -> SignedInPerson | None:
    """Who accepting signs in: the new pending account, or the one the inbox is on by now.
    None only if that account was deleted in the same moment."""
    user_id = await _open_pending_account(connection, sign_up, now)
    if user_id is None:  # another tab, or an account that added this email meanwhile
        user_id = await account_of(connection, sign_up.address)
        return None if user_id is None else await signed_in_person(connection, user_id)
    await record_acceptance(
        connection, user_id, sign_up.agreement_version, AgreementChannel.WEB, now
    )
    await accept_email_terms(connection, user_id, NOTICE_VERSION, now)
    return await signed_in_person(connection, user_id)
