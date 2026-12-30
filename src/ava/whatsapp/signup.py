"""A stranger signs up in Yosan's WhatsApp chat (D89), as a Telegram newcomer does (D78).

The chat shows the agreement's summary, and "setuju" sends back the version it showed.
The same "setuju" renews the agreement for someone whose chat already has an account and
who owes a newer version: a WhatsApp-only person can't reach the web or Telegram to read
it there. For a stranger, nothing is kept until then: one transaction makes the person
(approved at once: personal use is open), their WhatsApp and their acceptance, so a
refused sign-up leaves nothing.

No name is kept. Telegram gives a name and a username; WhatsApp's profile name isn't read,
so the admin's notice names the Yosan id alone. The phone number is kept as a connect
keeps it (D71): only when WhatsApp gives it, and never shown to the admin.

A chat WAHA knows no LID for yet signs nobody up (`no_lid`): no new account is keyed on a
number. A LID chat whose number still keys an older account's row takes that account over
instead of opening a second one (number_rows.py: adopt_number_row, bug hunt 115).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.agreement.registration import StaleAgreementError
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.whatsapp.connect import (
    WhatsAppChat,
    find_chat_owner,
    is_on_another_account,
)
from ava.whatsapp.number_rows import adopt_number_row, is_waiting_for_lid
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms

# One sign-up at a time per phone (or per chat, when WhatsApp gives no phone), so two
# "setuju"s sent together make one person. Released at commit or rollback.
TAKE_TURN = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


class SignUpStatus(StrEnum):
    JOINED = "joined"  # a new person, let in now
    KNOWN = "known"  # the chat already belongs to an account: its acceptance is recorded
    TAKEN = "taken"  # this phone is on another account, which connects it with a code
    BLOCKED = "blocked"  # it belonged to a blocked person the purge deleted (D91)
    NO_LID = "no_lid"  # WAHA knows no LID for this chat yet: nothing kept, send again later


@dataclass(frozen=True)
class SignUp:
    status: SignUpStatus
    user_id: uuid.UUID | None  # none when TAKEN


@dataclass(frozen=True)
class Signing:
    """A "setuju" from a chat: the agreement version it was shown, the version of
    WhatsApp's clauses in it (D90), and the language it was shown in, which becomes the
    person's."""

    chat: WhatsAppChat
    version: int
    terms_version: int
    language: str
    # Only WhatsApp's clauses were shown, to someone already on an agreement: their
    # "setuju" accepts those alone, never the agreement (bug 126).
    is_terms_only: bool = False


async def sign_up_chat(connection: AsyncConnection, signing: Signing, now: datetime) -> SignUp:
    """Makes the person behind this chat with their acceptance, or records the acceptance
    of the account the chat already belongs to.

    Raises StaleAgreementError when the agreement or WhatsApp's clauses shown aren't the
    current ones: nobody accepts a text they weren't shown. So too for the clauses alone
    from a chat with no account: they never open one.
    """
    if signing.version != CURRENT_VERSION or signing.terms_version != NOTICE_VERSION:
        raise StaleAgreementError
    chat = signing.chat
    await _take_turn(connection, chat)
    owner = await find_chat_owner(connection, chat) or await adopt_number_row(connection, chat)
    if owner is not None:
        await _accept(connection, owner, signing, now)
        return SignUp(SignUpStatus.KNOWN, owner)
    if signing.is_terms_only:
        # The chat lost its account since the clauses were shown: the clauses alone open no
        # account, so the chat is shown the whole agreement again, as for an old one.
        raise StaleAgreementError
    if is_waiting_for_lid(chat):
        return SignUp(SignUpStatus.NO_LID, None)  # no new account keyed on a number
    user_id = uuid.uuid4()
    if await is_on_another_account(connection, chat, user_id):
        return SignUp(SignUpStatus.TAKEN, None)
    await _add_person(connection, user_id, signing.language, now)
    await connection.execute(
        insert(whatsapp_accounts).values(
            user_id=user_id, whatsapp_id=chat.whatsapp_id, phone=chat.phone, connected_at=now
        )
    )
    await _accept(connection, user_id, signing, now)
    return SignUp(SignUpStatus.JOINED, user_id)


async def _accept(
    connection: AsyncConnection, user_id: uuid.UUID, signing: Signing, now: datetime
) -> None:
    """The texts the chat showed: the agreement (unless only the clauses were shown), and
    WhatsApp's clauses (D90)."""
    if not signing.is_terms_only:
        await record_acceptance(
            connection, user_id, signing.version, AgreementChannel.WHATSAPP, now
        )
    await accept_whatsapp_terms(connection, user_id, signing.terms_version, now)


async def _take_turn(connection: AsyncConnection, chat: WhatsAppChat) -> None:
    """Sign-ups for the same chat, or the same phone, wait for each other. The chat's lock
    comes first and the phone's second, always in that order, so two can't deadlock."""
    await connection.execute(TAKE_TURN, {"key": f"whatsapp-sign-up:{chat.whatsapp_id}"})
    if chat.phone is not None:
        await connection.execute(TAKE_TURN, {"key": f"whatsapp-sign-up-phone:{chat.phone}"})


async def _add_person(
    connection: AsyncConnection, user_id: uuid.UUID, language: str, now: datetime
) -> None:
    """An approved person with no Telegram: the chat is the one they have (D78)."""
    await connection.execute(
        insert(users).values(
            user_id=user_id,
            telegram_user_id=None,
            approval_status=ApprovalStatus.APPROVED,
            time_zone=DEFAULT_TIME_ZONE,
            created_at=now,
            language=language,
        )
    )
