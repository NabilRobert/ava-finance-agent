"""Re-keying the WhatsApp rows still keyed by number onto their LID (bug 125, D71).

Since bug 125 a chat reaches an account only by its own id, so a person connected as
`<number>@c.us` whose messages now arrive as a LID matches nobody. This asks WAHA which LID
holds each such number now (`GET /api/{session}/lids/pn/{phone}`, read by waha_lids.py)
and moves the row onto it. The WhatsApp service runs it at each start with the LIDs it
looked up (`rekey_known_lids`); `ava whatsapp-rekey-numbers` asks WAHA itself, for a dry run.

A row moves only when WAHA names a LID, and the chat with that LID and phone isn't another
account's already (`connect.py: blocking_account`). The trap: WAHA names whoever holds the
number now, so a recycled number goes to its new holder; that residual is D71's.

A row that can't move because its number's LID or phone is another account's (`taken`) is
left as it is and flagged for the admin (number_rows.py: flag_blocked_rows), never dropped:
it may be a person whose LID reached Yosan before its phone did (bug hunt 118).

Two traps the bug hunt found (115), and how each is closed:
- WAHA naming one LID for two numbers: it can't be both people's, so neither row moves, and
  the dry run says so too, since it is decided before any row moves;
- a chat connecting with the LID mid-run: each move has its own savepoint, so the unique
  index's refusal counts that row as taken and keeps every other move.

Nothing but counts is reported, plus Yosan ids for a flagged row: no number, LID or name,
no database error's text, and no message is read.
"""

import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from urllib.parse import quote

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.connect import PHONE_SUFFIX, WhatsAppChat, blocking_account, owner_of
from ava.whatsapp.number_rows import BlockedRow, flag_blocked_rows, mark_asked
from ava.whatsapp.waha_lids import UnreadableLookupError, is_lid, lid_from_answer

WAHA_API_KEY_HEADER: Final = "X-Api-Key"  # as src/whatsapp/waha.py sends it, never in a URL
# A row WAHA answered for without a LID to move onto is asked again only after this, so a
# service restarting often doesn't ask WhatsApp's servers about it each time (ban risk).
ASK_AGAIN_AFTER: Final = timedelta(days=1)

# The phone's digits to the LID WAHA pairs with it now; None when it knows none. Raises
# httpx.HTTPError when WAHA can't be asked, UnreadableLookupError when its answer isn't a
# LID or "none", LookupFailedError when the service couldn't ask WAHA about this number.
LidLookup = Callable[[str], Awaitable[str | None]]


class LookupFailedError(Exception):
    """The WhatsApp service reported it couldn't ask WAHA about this number."""


class RekeyOutcome(StrEnum):
    REKEYED = "rekeyed"  # moved onto the LID WAHA named (or would be, in a dry run)
    NO_LID = "no_lid"  # WAHA pairs the number with no LID: left, asked again a day later
    TAKEN = "taken"  # its number's LID or phone is another account's: left and flagged
    SHARED_LID = "shared_lid"  # WAHA named this LID for another number too: neither moves
    LOOKUP_FAILED = "lookup_failed"  # WAHA couldn't be asked: left, try again later


@dataclass
class RekeyResult:
    outcomes: Counter[RekeyOutcome] = field(default_factory=Counter[RekeyOutcome])
    blocked: list[BlockedRow] = field(default_factory=list[BlockedRow])
    # Rows WAHA answered for that stay keyed by number (no_lid, taken, shared_lid).
    answered: list[str] = field(default_factory=list[str])


@dataclass(frozen=True)
class NumberRow:
    user_id: uuid.UUID
    whatsapp_id: str  # `<number>@c.us`
    phone: str  # the number's digits, from the row or from its id


def waha_lid_lookup(
    client: httpx.AsyncClient, base_url: str, api_key: str, session: str
) -> LidLookup:
    """WAHA's LID for a number, read as the WhatsApp service's startup run reads it."""

    async def lid_for(phone: str) -> str | None:
        path = f"{base_url}/api/{session}/lids/pn/{quote(phone, safe='')}"
        response = await client.get(path, headers={WAHA_API_KEY_HEADER: api_key})
        return lid_from_answer(response.status_code, response.content)

    return lid_for


async def rekey_numbers(
    connection: AsyncConnection,
    lookup: LidLookup,
    is_confirmed: bool,
    only_phones: Collection[str] | None = None,
) -> RekeyResult:
    """How each number-keyed row fared (only those with `only_phones`, when given); rows
    move only when `is_confirmed`. Every row is looked up before any moves, so a dry run
    counts what a real run does."""
    rows = [
        row
        for row in await _number_rows(connection)
        if only_phones is None or row.phone in only_phones
    ]
    answers = [await _ask_waha(lookup, row) for row in rows]
    named = Counter(answer for answer in answers if not isinstance(answer, RekeyOutcome))
    result = RekeyResult()
    for row, answer in zip(rows, answers, strict=True):
        if isinstance(answer, RekeyOutcome):
            outcome = answer
        elif named[answer] > 1:
            outcome = RekeyOutcome.SHARED_LID
        else:
            outcome = await _move(connection, row, answer, is_confirmed, result)
        result.outcomes[outcome] += 1
        if outcome not in (RekeyOutcome.REKEYED, RekeyOutcome.LOOKUP_FAILED):
            result.answered.append(row.whatsapp_id)
    return result


async def rekey_known_lids(
    connection: AsyncConnection,
    lids: Mapping[str, str | None],
    failed: Collection[str],
    now: datetime,
) -> tuple[RekeyResult, list[BlockedRow]]:
    """The re-key with what the WhatsApp service asked WAHA: `lids` maps a phone to its LID,
    or None when WAHA knows none; `failed` are the phones it couldn't ask about. Rows it
    named neither way are left for a later start. Also the blocked rows the admin is to be
    told about now, marked told."""

    async def known(phone: str) -> str | None:
        if phone not in lids:
            raise LookupFailedError
        return lids[phone]

    result = await rekey_numbers(connection, known, True, set(lids) | set(failed))
    await mark_asked(connection, result.answered, now)
    return result, await flag_blocked_rows(connection, result.blocked, now)


async def number_phones(connection: AsyncConnection, now: datetime) -> list[str]:
    """The numbers due a lookup, never-asked rows first: WAHA last answered for the rest
    over ASK_AGAIN_AFTER ago."""
    due = await connection.execute(
        select(whatsapp_accounts.c.phone, whatsapp_accounts.c.whatsapp_id)
        .where(
            whatsapp_accounts.c.whatsapp_id.like(f"%{PHONE_SUFFIX}"),
            or_(
                whatsapp_accounts.c.lid_asked_at.is_(None),
                whatsapp_accounts.c.lid_asked_at < now - ASK_AGAIN_AFTER,
            ),
        )
        .order_by(whatsapp_accounts.c.lid_asked_at.nulls_first(), whatsapp_accounts.c.whatsapp_id)
    )
    return [row.phone or row.whatsapp_id[: -len(PHONE_SUFFIX)] for row in due]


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
    """The LID WAHA names for the row's number, or why there is none to move onto. A lookup
    that hands back anything but a LID fails, so no row is keyed on it."""
    try:
        lid = await lookup(row.phone)
    except (httpx.HTTPError, UnreadableLookupError, LookupFailedError):
        return RekeyOutcome.LOOKUP_FAILED
    if lid is None:
        return RekeyOutcome.NO_LID
    return lid if is_lid(lid) else RekeyOutcome.LOOKUP_FAILED


async def _move(
    connection: AsyncConnection,
    row: NumberRow,
    lid: str,
    is_confirmed: bool,
    result: RekeyResult,
) -> RekeyOutcome:
    """Moves the row onto `lid` (when `is_confirmed`), or notes in `result` the account in
    its way."""
    blocking = await blocking_account(connection, WhatsAppChat(lid, row.phone), row.user_id)
    if blocking is None and is_confirmed:
        try:
            async with connection.begin_nested():  # a refusal undoes this move only
                await connection.execute(
                    update(whatsapp_accounts)
                    .where(whatsapp_accounts.c.whatsapp_id == row.whatsapp_id)
                    .values(whatsapp_id=lid, phone=row.phone, lid_asked_at=None)
                )
        except IntegrityError:  # a chat connected with the LID since the check above
            blocking = await owner_of(connection, lid)
            if blocking is None:
                return RekeyOutcome.TAKEN
    if blocking is None:
        return RekeyOutcome.REKEYED
    result.blocked.append(BlockedRow(row.whatsapp_id, row.user_id, blocking))
    return RekeyOutcome.TAKEN
