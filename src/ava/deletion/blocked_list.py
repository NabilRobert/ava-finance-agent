"""The blocked list (D91): so a blocked account can't sign up again once it is deleted.

When the daily purge deletes a blocked person, it first keeps a keyed fingerprint (HMAC, as
the email codes) of each identifier they had: the Telegram user id, the WhatsApp id, the
phone, and the email's key (bug 86). Sign-up checks the newcomer's identifiers against it:
Telegram's registration (src/ava/agreement/registration.py), a web sign-up by email and its
Connect Telegram (D94), and WhatsApp's sign-up and connect call `is_blocked`. Only someone
blocked is listed, never a person who deleted themselves or asked the admin.

The admin can't read the list, only count it, and remove an entry by typing the Telegram id,
the phone, the WhatsApp id or the email: `candidates` turns what was typed into each
identifier it could be.
"""

import hashlib
import hmac
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.blocked_tables import blocked_fingerprints
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.crypto import derived_key
from ava.metadata.vocabulary import ApprovalStatus
from ava.signin.email_address import email_key

BLOCKED_KEY_CONTEXT = b"yosan blocked list v1"
WHATSAPP_PHONE_SUFFIX = "@c.us"  # a WhatsApp id that is still the number (D71)


class IdentifierKind(StrEnum):
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    PHONE = "phone"
    EMAIL = "email"  # the email's key, so Gmail's aliases match too (bug 86)


@dataclass(frozen=True)
class Identifier:
    kind: IdentifierKind
    value: str


def blocked_list_key(master_key: bytes) -> bytes:
    """The list's own key, so the master key itself never hashes an identifier."""
    return derived_key(master_key, BLOCKED_KEY_CONTEXT)


def normalised(identifier: Identifier) -> str:
    """The one form of an identifier that is hashed, and that the accounts hold."""
    if identifier.kind == IdentifierKind.WHATSAPP:
        return identifier.value.strip().lower()
    if identifier.kind == IdentifierKind.EMAIL:
        return email_key(identifier.value)
    return "".join(character for character in identifier.value if character.isdigit())


def fingerprint(key: bytes, identifier: Identifier) -> str:
    message = f"{identifier.kind.value}:{normalised(identifier)}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


async def identifiers_of(connection: AsyncConnection, user_id: uuid.UUID) -> list[Identifier]:
    """Every chat identifier Yosan holds for the person, and their email."""
    found: list[Identifier] = []
    telegram_id = await connection.scalar(
        select(users.c.telegram_user_id).where(users.c.user_id == user_id)
    )
    if telegram_id is not None:
        found.append(Identifier(IdentifierKind.TELEGRAM, str(telegram_id)))
    whatsapp = (
        await connection.execute(
            select(whatsapp_accounts.c.whatsapp_id, whatsapp_accounts.c.phone).where(
                whatsapp_accounts.c.user_id == user_id
            )
        )
    ).first()
    if whatsapp is not None:
        found.append(Identifier(IdentifierKind.WHATSAPP, whatsapp.whatsapp_id))
        if whatsapp.phone:
            found.append(Identifier(IdentifierKind.PHONE, whatsapp.phone))
    email = await connection.scalar(
        select(account_emails.c.email).where(account_emails.c.user_id == user_id)
    )
    if email is not None:
        found.append(Identifier(IdentifierKind.EMAIL, email))
    return found


async def list_if_blocked(
    connection: AsyncConnection, key: bytes, user_id: uuid.UUID, today: date
) -> bool:
    """Called by the purge just before it deletes a person: a blocked one is listed by
    fingerprint. False, and nothing kept, for anyone not blocked."""
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    if status != ApprovalStatus.DECLINED:
        return False
    for identifier in await identifiers_of(connection, user_id):
        await connection.execute(
            insert(blocked_fingerprints)
            .values(
                fingerprint=fingerprint(key, identifier),
                identifier_kind=identifier.kind.value,
                listed_on=today,
            )
            .on_conflict_do_nothing()
        )
    return True


class MissingBlockedKeyError(RuntimeError):
    """Deleting a blocked person without listing them would let them sign up again."""


async def list_or_refuse(
    connection: AsyncConnection, key: bytes | None, user_id: uuid.UUID, today: date
) -> None:
    """The purge's step before deleting a person: lists them if they're blocked, and
    refuses to go on for a blocked person without the key (src/ava/deletion/owners.py)."""
    if key is not None:
        await list_if_blocked(connection, key, user_id, today)
        return
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    if status == ApprovalStatus.DECLINED:
        raise MissingBlockedKeyError(
            "a blocked person is due for deletion but the purge has no blocked-list key: "
            "set AVA_MASTER_KEY for the jobs and run it again"
        )


async def is_blocked(
    connection: AsyncConnection, key: bytes, identifiers: Iterable[Identifier]
) -> bool:
    """Whether any of a newcomer's identifiers belonged to a blocked person."""
    prints = [fingerprint(key, identifier) for identifier in identifiers]
    if not prints:
        return False
    found = await connection.scalar(
        select(func.count())
        .select_from(blocked_fingerprints)
        .where(blocked_fingerprints.c.fingerprint.in_(prints))
    )
    return bool(found)


async def is_blocked_whatsapp(
    connection: AsyncConnection, master_key: bytes, whatsapp_id: str, phone: str | None
) -> bool:
    """WhatsApp's check before "setuju" opens an account or a connect links one: whether
    the chat's WhatsApp id or phone belonged to a blocked person the purge deleted."""
    identifiers = [Identifier(IdentifierKind.WHATSAPP, whatsapp_id)]
    if phone:
        identifiers.append(Identifier(IdentifierKind.PHONE, phone))
    return await is_blocked(connection, blocked_list_key(master_key), identifiers)


async def is_blocked_telegram(
    connection: AsyncConnection, master_key: bytes, telegram_user_id: int
) -> bool:
    """Connect Telegram's check before a web sign-up links this Telegram (D94): whether it
    belonged to a blocked person the purge deleted, so that Telegram can't come back through
    an email account."""
    telegram = Identifier(IdentifierKind.TELEGRAM, str(telegram_user_id))
    return await is_blocked(connection, blocked_list_key(master_key), [telegram])


async def is_blocked_email(connection: AsyncConnection, master_key: bytes, address: str) -> bool:
    """A web sign-up's check before it opens an account (D94): whether this email belonged to
    a blocked person the purge deleted (bug 86)."""
    email = Identifier(IdentifierKind.EMAIL, address)
    return await is_blocked(connection, blocked_list_key(master_key), [email])


async def count_blocked(connection: AsyncConnection) -> int:
    return await connection.scalar(select(func.count()).select_from(blocked_fingerprints)) or 0


def candidates(typed: str) -> list[Identifier]:
    """What the admin typed, as every identifier it could be: with an @, a WhatsApp id or an
    email; otherwise a number that may be a Telegram id, a phone, or a WhatsApp id that is
    still the number. A phone needs its country code (62…), as WhatsApp gives it."""
    text = typed.strip()
    if "@" in text:
        return [Identifier(IdentifierKind.WHATSAPP, text), Identifier(IdentifierKind.EMAIL, text)]
    digits = "".join(character for character in text if character.isdigit())
    if not digits:
        return []
    return [
        Identifier(IdentifierKind.TELEGRAM, digits),
        Identifier(IdentifierKind.PHONE, digits),
        Identifier(IdentifierKind.WHATSAPP, f"{digits}{WHATSAPP_PHONE_SUFFIX}"),
    ]


async def remove_blocked(connection: AsyncConnection, key: bytes, typed: str) -> int:
    """The admin's removal: deletes the entries what they typed matches; how many went."""
    prints = [fingerprint(key, identifier) for identifier in candidates(typed)]
    if not prints:
        return 0
    removed = await connection.execute(
        delete(blocked_fingerprints).where(blocked_fingerprints.c.fingerprint.in_(prints))
    )
    return removed.rowcount
