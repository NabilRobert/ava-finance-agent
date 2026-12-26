"""The sheet's link and the A1 code (design, sections 1 and 4).

A pasted link is only read, never fetched: the sheet's id is taken out of
`https://docs.google.com/spreadsheets/d/<id>/...` and its characters checked, so a link can't
make the server call anywhere else.

The A1 code proves the sheet is the person's: they type it in cell A1 of a sheet they made.
Each person has one live code, the same on the web and Telegram, kept only as a keyed hash
(HMAC-SHA256 with a key derived from the master key), so a database copy can't give a code
back. The hash binds the person too, so one person's code never matches on another's row.
"""

import hashlib
import hmac
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import RowMapping, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import sheet_link_codes
from ava.crypto import derived_key

# Google's ids are 44 characters today; the bounds leave room without taking any length.
SHEET_ID_CHARS = r"[A-Za-z0-9_-]{20,100}"
SHEETS_LINK = re.compile(
    rf"https://docs\.google\.com/spreadsheets/d/({SHEET_ID_CHARS})(?:[/?#].*)?"
)
SHEET_LINK_TEMPLATE = "https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
# No 0/O or 1/I, which look alike. No E either: Google reads "4E7" as 40,000,000 and keeps
# the number, so a code like that could never match.
CODE_ALPHABET = "23456789ABCDFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 6
CODE_LIFETIME = timedelta(minutes=30)
CODE_KEY_CONTEXT = b"ava sheet link codes"


@dataclass(frozen=True)
class LinkCode:
    code: str
    expires_at: datetime


def sheet_id_from(link: str) -> str | None:
    """The sheet's id from a pasted Sheets link; None for anything else."""
    found = SHEETS_LINK.fullmatch(link.strip())
    return found[1] if found else None


def sheet_link(sheet_id: str) -> str:
    return SHEET_LINK_TEMPLATE.format(sheet_id=sheet_id)


def code_key(master_key: bytes) -> bytes:
    """The codes' own key, so the master key itself never hashes anything people type."""
    return derived_key(master_key, CODE_KEY_CONTEXT)


def _normalised(typed: str) -> str:
    return "".join(typed.split()).upper()


def hash_code(key: bytes, user_id: uuid.UUID, typed: str) -> bytes:
    return hmac.new(key, user_id.bytes + _normalised(typed).encode(), hashlib.sha256).digest()


def code_matches(key: bytes, user_id: uuid.UUID, cell: object, stored_hash: bytes) -> bool:
    """A1 against the stored hash, ignoring case and spaces, in constant time.

    Google reads an all-digit code back as a number, so an int is compared as its digits
    (the alphabet has no 0, so no leading zero is lost).
    """
    if isinstance(cell, bool) or not isinstance(cell, str | int):
        return False
    return hmac.compare_digest(hash_code(key, user_id, str(cell)), stored_hash)


async def new_code(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID, now: datetime
) -> LinkCode:
    """A fresh code, replacing the person's live one."""
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    expires_at = now + CODE_LIFETIME
    values = {"code_hash": hash_code(code_key(master_key), user_id, code), "expires_at": expires_at}
    added = insert(sheet_link_codes).values(user_id=user_id, **values)
    await connection.execute(
        added.on_conflict_do_update(index_elements=[sheet_link_codes.c.user_id], set_=values)
    )
    return LinkCode(code, expires_at)


async def stored_code(connection: AsyncConnection, user_id: uuid.UUID) -> RowMapping | None:
    """The person's code row (code_hash, expires_at), expired or not."""
    found = await connection.execute(
        select(sheet_link_codes.c.code_hash, sheet_link_codes.c.expires_at).where(
            sheet_link_codes.c.user_id == user_id
        )
    )
    return found.mappings().first()


async def delete_code(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await connection.execute(delete(sheet_link_codes).where(sheet_link_codes.c.user_id == user_id))
