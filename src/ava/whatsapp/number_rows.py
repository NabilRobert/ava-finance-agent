"""The rows still keyed by a number (`<number>@c.us`), and the rules that retire them (bug 125).

A row is keyed on WAHA's LID for the chat. Before bug 125 a chat WAHA knew no LID for was
connected by its number. Since then (D71, amended 2026-12-25 after bug hunt 115):

- No new number-keyed rows: a chat with no LID yet can't sign up or connect. It is asked to
  wait and send again (`is_waiting_for_lid`), and nothing is kept.
- An old row moves onto a LID when WAHA pairs its number with one: the WhatsApp service runs
  the re-key at startup (rekey.py), and a sign-up from a LID chat with that phone takes the
  row over (`adopt_number_row`), so a WhatsApp-only person whose LID appears keeps their
  account and no second one opens.
- A row is dropped only when it can't be moved: its number is now another account's, either
  found by the re-key (`taken`) or by a code connecting that LID to another account
  (`drop_number_row_of_others`). Each drop is logged as a count, never an id.

The trap these accept: WAHA pairs a LID with whoever holds the number now, so a recycled
number's next holder takes over a row still keyed by it. The startup re-key keeps such rows
few, and the rest is a documented residual (D71).
"""

import logging
import uuid
from typing import Literal

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.whatsapp_tables import whatsapp_accounts
from ava.whatsapp.connect import PHONE_SUFFIX, WhatsAppChat, is_on_another_account, owner_of

log = logging.getLogger(__name__)

# Why rows went: the re-key found their number's LID or phone on another account, or a code
# connected their number's LID to another account.
DropReason = Literal["rekey_taken", "connected_elsewhere"]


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


async def drop_number_row_of_others(
    connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID
) -> int:
    """How many rows went: another account's row keyed on this LID chat's number, once a code
    connects that LID to `user_id`. It can't be moved onto a LID that is now `user_id`'s, so
    it would only let the number reach the old account."""
    if chat.phone is None or is_waiting_for_lid(chat):
        return 0
    dropped = await connection.execute(
        delete(whatsapp_accounts).where(
            whatsapp_accounts.c.whatsapp_id == f"{chat.phone}{PHONE_SUFFIX}",
            whatsapp_accounts.c.user_id != user_id,
        )
    )
    log_drops(dropped.rowcount, "connected_elsewhere")
    return dropped.rowcount


async def drop_number_row(connection: AsyncConnection, whatsapp_id: str) -> None:
    """One number-keyed row the re-key couldn't move, since its number is another account's."""
    await connection.execute(
        delete(whatsapp_accounts).where(whatsapp_accounts.c.whatsapp_id == whatsapp_id)
    )


def log_drops(count: int, reason: DropReason) -> None:
    """A count and a reason: never a number, LID or person. WARNING, so it shows in the
    server's logs, where no INFO handler is set up."""
    if count:
        log.warning("whatsapp_number_rows_dropped count=%d reason=%s", count, reason)
