"""Re-keying the WhatsApp rows still keyed by number, once, after bug 125 (D71).

Since bug 125 a chat reaches an account only by its own id, so a person connected as
`<number>@c.us` whose messages now arrive as a LID matches nobody and must reconnect. This
asks WAHA which LID holds each such number now, with the same lookup the WhatsApp service's
`identify` uses (`GET /api/{session}/lids/pn/{phone}`), and moves the row onto it, so fewer
people have to reconnect.

A row moves only when WAHA names a LID, and the chat with that LID and phone isn't another
account's already (`connect.py: is_on_another_account`: the LID's own row, or the phone on
another account's LID row, a sign the number has moved on). The trap: WAHA names whoever
holds the number now, so a number recycled before this runs would go to its new holder,
which is what bug 125 closed. That's why it runs once, soon after the deploy, with the
owner's OK (docs/deploy.md), and not on its own.

Two traps the bug hunt found (115), and how each is closed:
- WAHA naming one LID for two numbers: it can't be both people's, so neither row moves, and
  the dry run says so too, since it is decided before any row moves;
- a chat connecting with the LID mid-run: each move has its own savepoint, so the unique
  index's refusal counts that row as taken and keeps every other move.

Nothing but counts is reported: no number, LID or name, no database error's text, and no
message is read.
"""

import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.connect import PHONE_SUFFIX, WhatsAppChat, is_on_another_account

WAHA_API_KEY_HEADER: Final = "X-Api-Key"  # as src/whatsapp/waha.py sends it, never in a URL
HTTP_NOT_FOUND: Final = 404  # WAHA's answer for a number it pairs with no LID

# The phone's digits to the LID WAHA pairs with it now; None when it knows none. Raises
# httpx.HTTPError when WAHA can't be asked, ValidationError when its answer isn't a pairing.
LidLookup = Callable[[str], Awaitable[str | None]]


class RekeyOutcome(StrEnum):
    REKEYED = "rekeyed"  # moved onto the LID WAHA named (or would be, in a dry run)
    NO_LID = "no_lid"  # WAHA pairs the number with no LID: left as it is
    TAKEN = "taken"  # that LID or the phone is on another account already: left as it is
    SHARED_LID = "shared_lid"  # WAHA named this LID for another number too: neither moves
    LOOKUP_FAILED = "lookup_failed"  # WAHA couldn't be asked: left, try again later


class WahaPairing(BaseModel):
    """WAHA's answer to a LID lookup; its other fields are ignored."""

    lid: str | None = None  # None: WAHA knows no LID for the number


@dataclass(frozen=True)
class NumberRow:
    user_id: uuid.UUID
    whatsapp_id: str  # `<number>@c.us`
    phone: str  # the number's digits, from the row or from its id


def waha_lid_lookup(
    client: httpx.AsyncClient, base_url: str, api_key: str, session: str
) -> LidLookup:
    """WAHA's LID for a number, read the way `WahaGateway.identify` reads it."""

    async def lid_for(phone: str) -> str | None:
        path = f"{base_url}/api/{session}/lids/pn/{quote(phone, safe='')}"
        response = await client.get(path, headers={WAHA_API_KEY_HEADER: api_key})
        if response.status_code == HTTP_NOT_FOUND:
            return None
        response.raise_for_status()
        return WahaPairing.model_validate_json(response.content).lid or None

    return lid_for


async def rekey_numbers(
    connection: AsyncConnection, lookup: LidLookup, is_confirmed: bool
) -> Counter[RekeyOutcome]:
    """How each number-keyed row fared; rows move only when `is_confirmed`. Every row is
    looked up before any moves, so a dry run counts what a real run does."""
    rows = await _number_rows(connection)
    answers = [await _ask_waha(lookup, row) for row in rows]
    named = Counter(answer for answer in answers if not isinstance(answer, RekeyOutcome))
    outcomes: Counter[RekeyOutcome] = Counter()
    for row, answer in zip(rows, answers, strict=True):
        if isinstance(answer, RekeyOutcome):
            outcome = answer
        elif named[answer] > 1:
            outcome = RekeyOutcome.SHARED_LID
        else:
            outcome = await _move(connection, row, answer, is_confirmed)
        outcomes[outcome] += 1
    return outcomes


async def _number_rows(connection: AsyncConnection) -> list[NumberRow]:
    rows = await connection.execute(
        select(
            whatsapp_accounts.c.user_id, whatsapp_accounts.c.whatsapp_id, whatsapp_accounts.c.phone
        )
        .where(whatsapp_accounts.c.whatsapp_id.like(f"%{PHONE_SUFFIX}"))
        .order_by(whatsapp_accounts.c.whatsapp_id)
    )
    return [
        NumberRow(row.user_id, row.whatsapp_id, row.phone or row.whatsapp_id[: -len(PHONE_SUFFIX)])
        for row in rows
    ]


async def _ask_waha(lookup: LidLookup, row: NumberRow) -> str | RekeyOutcome:
    """The LID WAHA names for the row's number, or why there is none to move onto."""
    try:
        lid = await lookup(row.phone)
    except (httpx.HTTPError, ValidationError):  # down, refusing, or an answer it can't read
        return RekeyOutcome.LOOKUP_FAILED
    return RekeyOutcome.NO_LID if lid is None else lid


async def _move(
    connection: AsyncConnection, row: NumberRow, lid: str, is_confirmed: bool
) -> RekeyOutcome:
    if await is_on_another_account(connection, WhatsAppChat(lid, row.phone), row.user_id):
        return RekeyOutcome.TAKEN
    if not is_confirmed:
        return RekeyOutcome.REKEYED
    try:
        async with connection.begin_nested():  # a refusal undoes this move only
            await connection.execute(
                update(whatsapp_accounts)
                .where(whatsapp_accounts.c.whatsapp_id == row.whatsapp_id)
                .values(whatsapp_id=lid, phone=row.phone)
            )
    except IntegrityError:  # a chat connected with the LID since the check above
        return RekeyOutcome.TAKEN
    return RekeyOutcome.REKEYED
