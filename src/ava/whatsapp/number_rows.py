"""The rows still keyed by a number (`<number>@c.us`), and the rules for them (bug 125).

A row is keyed on WAHA's LID for the chat. Before bug 125 a chat WAHA knew no LID for was
connected by its number. Since then (D71, amended after bug hunts 115 and 118):

- No new number-keyed rows: a chat with no LID yet can't sign up or connect. It is asked to
  wait and send again (`is_waiting_for_lid`), and nothing is kept.
- An old row moves onto a LID when WAHA pairs its number with one: the WhatsApp service runs
  the re-key at startup (rekey.py), and a sign-up from a LID chat with that phone takes the
  row over (`adopt_number_row`), so a WhatsApp-only person whose LID appears keeps their
  account and no second one opens.
- A row is never dropped by itself. One that can't move because its number's LID or phone
  is on another account is left and flagged: a log line with both accounts' Yosan ids, and
  the admin told once (`flag_blocked_rows`), to reconcile by hand. Dropping it could strand
  a person whose LID reached Yosan before its phone did, so a second account opened.

The trap these accept: WAHA pairs a LID with whoever holds the number now, so a recycled
number's next holder takes over a row still keyed by it. The startup re-key keeps such rows
few, and the rest is a documented residual (D71).
"""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.connect import PHONE_SUFFIX, WhatsAppChat, is_on_another_account, owner_of

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BlockedRow:
    """A number-keyed row the re-key couldn't move, and the account in its way."""

    whatsapp_id: str  # `<number>@c.us`: used to mark the row, never logged or sent
    user_id: uuid.UUID  # the row's account
    blocking_user_id: uuid.UUID  # the account holding its number's LID or phone


def is_waiting_for_lid(chat: WhatsAppChat) -> bool:
    """Whether the chat is still named by its number: WAHA had no LID for it yet."""
    return chat.whatsapp_id.endswith(PHONE_SUFFIX)


async def adopt_number_row(connection: AsyncConnection, chat: WhatsAppChat) -> uuid.UUID | None:
    """The account whose row is keyed on this LID chat's number, moved onto the LID; None
    when there is none, the chat has no LID or phone, or the phone is kept on another
    account's LID (bug 59b), as the re-key leaves it. WAHA named this pairing when the
    service identified the chat, so this is the re-key for one row, done when the chat asks."""
    if chat.phone is None or is_waiting_for_lid(chat):
        return None
    number_id = f"{chat.phone}{PHONE_SUFFIX}"
    owner = await owner_of(connection, number_id)
    if owner is None or await is_on_another_account(connection, chat, owner):
        return None
    await connection.execute(
        update(whatsapp_accounts)
        .where(whatsapp_accounts.c.whatsapp_id == number_id)
        .values(whatsapp_id=chat.whatsapp_id)
    )
    return owner


async def mark_asked(
    connection: AsyncConnection, whatsapp_ids: Sequence[str], now: datetime
) -> None:
    """WAHA answered for these rows without a LID they could move onto: ask again later."""
    if whatsapp_ids:
        await connection.execute(
            update(whatsapp_accounts)
            .where(whatsapp_accounts.c.whatsapp_id.in_(whatsapp_ids))
            .values(lid_asked_at=now)
        )


async def flag_blocked_rows(
    connection: AsyncConnection, blocked: Sequence[BlockedRow], now: datetime
) -> list[BlockedRow]:
    """The blocked rows the admin hasn't been told about yet, now marked told, each logged
    with both Yosan ids: never a number or LID."""
    newly: list[BlockedRow] = []
    for row in blocked:
        marked = await connection.execute(
            update(whatsapp_accounts)
            .where(
                whatsapp_accounts.c.whatsapp_id == row.whatsapp_id,
                whatsapp_accounts.c.flagged_at.is_(None),
            )
            .values(flagged_at=now)
        )
        if marked.rowcount:
            newly.append(row)
        # WARNING, so it shows in the server's logs, where no INFO handler is set up.
        log.warning(
            "whatsapp_number_row_blocked user_id=%s blocking_user_id=%s",
            row.user_id,
            row.blocking_user_id,
        )
    return newly
