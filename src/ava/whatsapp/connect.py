"""Connecting a WhatsApp to a Yosan account by a code (D71, W3).

1. The web's "Connect WhatsApp" (or the bot, under /web) asks for a code: 6 digits, one use,
   5 minutes, kept only as a SHA-256 hash. A new code replaces the person's older one.
2. The person sends "HUBUNGKAN <code>" to Yosan's number. The code is claimed by that
   WhatsApp, and Yosan asks back with the account masked ("@r***a"), so a code that reached
   the wrong person is caught before anything connects.
3. "YA" from the same WhatsApp, within the 5 minutes, connects it (confirm.py). The
   question carries WhatsApp's clauses (D90), so "YA" also accepts them: only then is the
   phone kept, in the same transaction. A claim keeps which version of the clauses it
   showed, not the phone.

A WhatsApp already connected to another account is refused: no merging of accounts. A
6-digit code can be guessed, so the WhatsApp service limits wrong codes per chat
(src/whatsapp/limits.py), and the masked account plus the web's "Connected" status catch
a guess that lands.

People are keyed on WhatsApp's LID. When WAHA doesn't know a LID at first contact, a person
is connected as `<number>@c.us`. A chat reaches an account only by its own id, never by
its phone: a number-keyed row is never moved onto a new LID (bug 125). WAHA pairs a LID with
whoever holds the number now, so moving would hand the account to the next holder of a
recycled number. Once WAHA knows such a person's LID, their messages arrive as it and match
nobody: they get the newcomer guide, and reconnect once with a fresh code, which replaces
their row. `ava whatsapp-rekey-numbers` re-keys the rows WAHA confirms, once, after a deploy.

A phone kept on another account's LID refuses a claim, so one phone never joins two accounts
(bug 59b); a number-keyed row doesn't, since it may be the number's last holder. When a
chat with a LID connects or signs up, another account's row keyed on that number is dropped:
the number has just shown it belongs to this chat.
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
from ava.people.businesses import token_hash
from ava.signin.email_address import MASK, masked_email
from ava.whatsapp.terms import NOTICE_VERSION

CONNECT_CODE_LIFETIME = timedelta(minutes=5)  # as the sign-in plan's codes (Q8, Q9)
CODE_DIGITS = 6
CODE_TRIES = 5  # fresh codes drawn before giving up on one nobody else holds
CONNECT_WORD = "HUBUNGKAN"  # the message is "HUBUNGKAN 482913" (W3)
# WhatsApp's own link to a chat (W1: it only opens a chat the person then starts), and the
# one parameter it takes: text typed in, ready to send. Every wa.me link is built here.
CHAT_LINK = "https://wa.me/{number}"
TYPED_TEXT = "?text={text}"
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
        return chat_link(number, self.message)


def chat_link(number: str, text: str | None = None) -> str:
    """Opens a chat with Yosan's number, with `text` typed in; None opens it empty. Nobody
    needs to save the number first, and Yosan still never writes first (W1)."""
    link = CHAT_LINK.format(number=number)
    if text is None:
        return link
    return link + TYPED_TEXT.format(text=quote(text))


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
    """The person connected to this exact chat id; None for any other chat, even one whose
    phone matches a number-keyed person, since that may be the number's next holder."""
    found = await owner_of(connection, chat.whatsapp_id)
    if found is not None and chat.phone is not None:
        await _keep_phone(connection, found, chat.phone)
    return found


async def owner_of(connection: AsyncConnection, whatsapp_id: str) -> uuid.UUID | None:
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
    """Whether this chat already belongs to an account other than `user_id`: by its own id,
    or by its phone on another account's LID row, for the same phone writing as its number
    while WAHA can't look its LID up (bug 59b). A number-keyed row with the phone doesn't
    count: it may be the number's last holder, and the new one must be able to connect
    (bug 125). Matching by phone only refuses a claim; messages never reach an account by
    phone."""
    owner = await owner_of(connection, chat.whatsapp_id)
    if owner is not None:
        return owner != user_id
    if chat.phone is None:
        return False
    phone_owner = select(whatsapp_accounts.c.user_id).where(
        whatsapp_accounts.c.phone == chat.phone,
        whatsapp_accounts.c.user_id != user_id,
        whatsapp_accounts.c.whatsapp_id.not_like(f"%{PHONE_SUFFIX}"),
    )
    return bool(await connection.scalar(select(exists(phone_owner))))


async def drop_number_row_of_others(
    connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID
) -> None:
    """Another account's row keyed on this chat's number goes once a chat with a LID and
    that phone joins `user_id`: the number belongs to this chat now, so the old row must not
    be reached by the number, nor re-keyed onto this LID later (bug 125)."""
    if chat.phone is None or chat.whatsapp_id.endswith(PHONE_SUFFIX):
        return
    await connection.execute(
        delete(whatsapp_accounts).where(
            whatsapp_accounts.c.whatsapp_id == f"{chat.phone}{PHONE_SUFFIX}",
            whatsapp_accounts.c.user_id != user_id,
        )
    )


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
