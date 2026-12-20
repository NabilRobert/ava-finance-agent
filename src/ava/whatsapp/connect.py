"""Connecting a WhatsApp to a Yosan account by a code (D71, W3).

1. The web's "Connect WhatsApp" (or the bot, under /web) asks for a code: 6 digits, one use,
   5 minutes, kept only as a SHA-256 hash. A new code replaces the person's older one.
2. The person sends "HUBUNGKAN <code>" to Yosan's number. The code is claimed by that
   WhatsApp, and Yosan asks back with the account masked ("@r***a"), so a code that reached
   the wrong person is caught before anything connects.
3. "YA" from the same WhatsApp, within the 5 minutes, connects it. The question carries
   WhatsApp's clauses (D90), so "YA" also accepts them: only then is the phone kept, in
   the same transaction. A claim keeps which version of the clauses it showed, not the
   phone.

A WhatsApp already connected to another account is refused: no merging of accounts. A
6-digit code can be guessed, so the WhatsApp service limits wrong codes per chat
(src/whatsapp/limits.py), and the masked account plus the web's "Connected" status catch
a guess that lands.

People are keyed on WhatsApp's LID. When WAHA doesn't know a LID at first contact, a person
is connected as `<number>@c.us`; once WAHA learns the LID, their messages arrive as it and
would match nobody. The LID then takes that row's place: the move hands the account to
whoever holds the number at that moment, which is also what connecting by number meant. A
person already on a LID is never moved, so a recycled number reaches nothing. A claim moves
the row first too, and also refuses a phone kept on another account's LID, so one phone
never joins two accounts by either id (bugs 59, 59b).

Adapted from the finance tracker (financed-the-tracker,
migrations/versions/0005_move_to_lid.py at f9482b5): the same move and the same second
look after a concurrent move, in Python, since the table here is outside row security.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from urllib.parse import quote

from sqlalchemy import delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.businesses import token_hash
from ava.signin.email_address import MASK, masked_email
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms

CONNECT_CODE_LIFETIME = timedelta(minutes=5)  # as the sign-in plan's codes (Q8, Q9)
CODE_DIGITS = 6
CODE_TRIES = 5  # fresh codes drawn before giving up on one nobody else holds
CONNECT_WORD = "HUBUNGKAN"  # the message is "HUBUNGKAN 482913" (W3)
CHAT_LINK = "https://wa.me/{number}?text={text}"  # WhatsApp's own link to a chat, text typed
PHONE_SUFFIX = "@c.us"  # a chat keyed on its number, before WAHA knew its LID


class ClaimStatus(StrEnum):
    ASK = "ask"  # the code is good: ask "YA" with the masked account
    UNKNOWN = "unknown"  # wrong, used or expired
    TAKEN = "taken"  # this WhatsApp is already another account's
    BLOCKED = "blocked"  # it belonged to a blocked person (D91): no answer


@dataclass(frozen=True)
class ConnectCode:
    code: str
    expires_at: datetime

    @property
    def message(self) -> str:
        """What the person sends to Yosan's number; the web and the bot fill it in."""
        return f"{CONNECT_WORD} {self.code}"

    def chat_link(self, number: str) -> str:
        """Opens a chat with Yosan's number with the message typed in, ready to send."""
        return CHAT_LINK.format(number=number, text=quote(self.message))


@dataclass(frozen=True)
class Claim:
    status: ClaimStatus
    account: str | None = None  # the masked account, when status is ASK


@dataclass(frozen=True)
class WhatsAppChat:
    """A WhatsApp chat as the service names it: its id, and the number when WhatsApp gave one."""

    whatsapp_id: str
    phone: str | None


def masked_account(display_name: str | None, username: str | None, email: str | None) -> str:
    """Enough to recognise one's own account, too little to learn someone else's: "@r***a".
    The Telegram username comes first, so nothing changes for people who had one; then the
    sign-in email, masked as "Connect Telegram" shows it ("r***@gmail.com"); the name last."""
    if email and not username:
        return masked_email(email)
    name = f"@{username}" if username else (display_name or "")
    if len(name) < len("@ab"):
        return name[:1] + MASK
    return name[: 2 if username else 1] + MASK + name[-1]


async def create_connect_code(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> ConnectCode:
    """A fresh code for this person; their older code stops working."""
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.expires_at <= now)
    )
    code = await _unused_code(connection, user_id)
    expires_at = now + CONNECT_CODE_LIFETIME
    values = {"code_hash": token_hash(code), "expires_at": expires_at, "claimed_by": None}
    statement = insert(whatsapp_connect_codes).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return ConnectCode(code, expires_at)


async def _unused_code(connection: AsyncConnection, user_id: uuid.UUID) -> str:
    """A code no one else holds now: two people can't share a live code."""
    for _ in range(CODE_TRIES):
        code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"
        held = exists().where(
            whatsapp_connect_codes.c.code_hash == token_hash(code),
            whatsapp_connect_codes.c.user_id != user_id,
        )
        if not await connection.scalar(select(held)):
            return code
    raise RuntimeError("no free WhatsApp code after several tries: try again")


async def find_chat_owner(connection: AsyncConnection, chat: WhatsAppChat) -> uuid.UUID | None:
    """The person connected to this chat, moving a number-keyed person onto their LID."""
    found = await _owner_of(connection, chat.whatsapp_id)
    if found is not None:
        if chat.phone is not None:
            await _keep_phone(connection, found, chat.phone)
        return found
    if chat.phone is None:
        return None  # no number to match a number-keyed person by
    number_id = f"{chat.phone}{PHONE_SUFFIX}"
    moved = await connection.scalar(
        update(whatsapp_accounts)
        .where(whatsapp_accounts.c.whatsapp_id == number_id)
        .values(whatsapp_id=chat.whatsapp_id, phone=chat.phone)
        .returning(whatsapp_accounts.c.user_id)
    )
    # A second message that waited on another's move finds the row already on the LID, so
    # the move matched nothing. Look again: this statement sees it.
    return moved or await _owner_of(connection, chat.whatsapp_id)


async def _owner_of(connection: AsyncConnection, whatsapp_id: str) -> uuid.UUID | None:
    return await connection.scalar(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.whatsapp_id == whatsapp_id)
    )


async def _keep_phone(connection: AsyncConnection, user_id: uuid.UUID, phone: str) -> None:
    await connection.execute(
        update(whatsapp_accounts)
        .where(
            whatsapp_accounts.c.user_id == user_id,
            whatsapp_accounts.c.phone.is_distinct_from(phone),
        )
        .values(phone=phone)
    )


async def is_on_another_account(
    connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID
) -> bool:
    """Whether this chat's phone already belongs to an account other than `user_id`, under
    either of its ids: a number-keyed row moves onto this LID first (bug 59), and a row on a
    LID with this phone counts too, for the same phone writing as its number while WAHA
    can't look its LID up (bug 59b). Matching by phone only refuses a claim: messages never
    reach an account by phone, so a recycled number still reaches nobody."""
    owner = await find_chat_owner(connection, chat)
    if owner is not None:
        return owner != user_id
    if chat.phone is None:
        return False
    phone_owner = select(whatsapp_accounts.c.user_id).where(
        whatsapp_accounts.c.phone == chat.phone, whatsapp_accounts.c.user_id != user_id
    )
    return bool(await connection.scalar(select(exists(phone_owner))))


async def claim_connect_code(
    connection: AsyncConnection, code: str, chat: WhatsAppChat, now: datetime
) -> Claim:
    """The chat sent "HUBUNGKAN <code>". The first chat to send a live code holds it."""
    found = (
        await connection.execute(
            select(
                whatsapp_connect_codes.c.user_id,
                users.c.display_name,
                users.c.username,
                account_emails.c.email,
            )
            .join(users, users.c.user_id == whatsapp_connect_codes.c.user_id)
            .outerjoin(account_emails, account_emails.c.user_id == users.c.user_id)
            .where(
                whatsapp_connect_codes.c.code_hash == token_hash(code),
                whatsapp_connect_codes.c.expires_at > now,
                whatsapp_connect_codes.c.claimed_by.is_(None)
                | (whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id),
            )
        )
    ).first()
    if found is None:
        return Claim(ClaimStatus.UNKNOWN)
    if await is_on_another_account(connection, chat, found.user_id):
        return Claim(ClaimStatus.TAKEN)
    # A chat answers one question at a time: an earlier code it sent is let go.
    await connection.execute(
        update(whatsapp_connect_codes)
        .where(whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id)
        .values(claimed_by=None, claimed_notice_version=None)
    )
    await connection.execute(
        update(whatsapp_connect_codes)
        .where(whatsapp_connect_codes.c.user_id == found.user_id)
        .values(claimed_by=chat.whatsapp_id, claimed_notice_version=NOTICE_VERSION)
    )
    masked = masked_account(found.display_name, found.username, found.email)
    return Claim(ClaimStatus.ASK, masked)


async def confirm_connect(
    connection: AsyncConnection, chat: WhatsAppChat, now: datetime
) -> uuid.UUID | None:
    """The chat answered "YA": accepts WhatsApp's clauses, connects it, and returns whose
    account it joined. None when it holds no live code, the clauses changed since the
    question, the account isn't approved any more, or the chat or its phone is someone
    else's."""
    used = (
        await connection.execute(
            delete(whatsapp_connect_codes)
            .where(
                whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id,
                whatsapp_connect_codes.c.expires_at > now,
            )
            .returning(
                whatsapp_connect_codes.c.user_id, whatsapp_connect_codes.c.claimed_notice_version
            )
        )
    ).first()
    if used is None or used.claimed_notice_version != NOTICE_VERSION:
        return None
    if not await _may_join(connection, chat, used.user_id):
        return None
    values = {"whatsapp_id": chat.whatsapp_id, "phone": chat.phone, "connected_at": now}
    statement = insert(whatsapp_accounts).values(user_id=used.user_id, **values)
    # Connecting again (a new phone, a new LID) replaces the person's older WhatsApp.
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await accept_whatsapp_terms(connection, used.user_id, NOTICE_VERSION, now)
    return used.user_id


async def _may_join(connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID) -> bool:
    """The account is still approved, and neither the chat nor its phone is another's. The
    claim checked the phone too, but kept it nowhere, so "YA" checks again (bug 59b)."""
    if not await _is_approved(connection, user_id):
        return False
    owner = await _owner_of(connection, chat.whatsapp_id)
    if owner is not None and owner != user_id:
        return False
    return not await is_on_another_account(connection, chat, user_id)


async def _is_approved(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    return status == ApprovalStatus.APPROVED


async def disconnect(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Forgets the person's WhatsApp, the number with it. False when none was connected."""
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    removed = await connection.execute(
        delete(whatsapp_accounts).where(whatsapp_accounts.c.user_id == user_id)
    )
    return removed.rowcount > 0


async def connected_at(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """When the person's WhatsApp was connected; None when it isn't."""
    return await connection.scalar(
        select(whatsapp_accounts.c.connected_at).where(whatsapp_accounts.c.user_id == user_id)
    )
