"""Now and then, one tip under a saved entry (D152): which one, if any, and remembering it.

Called by the save itself (entries/confirm.py), in its transaction, so both chats share
one rule and one memory, and the save's answer carries the tip. The chats word it
(chat_tip_kinds.py says why). The rule:
- only under a plain save: nothing corrected, not for a business, no other draft waiting;
  a paused account or an agreement still owed never gets this far, as the gate refuses
  the save;
- from the person's 3rd saved entry; at most one tip a day, their own day, both chats;
- each tip at most twice, the second at least 30 days after the first;
- most useful first (TIP_ORDER), only those the chat offers, none the person already uses.
So the tips end by themselves and need no off switch.

Choosing never breaks a save: it runs in a savepoint, and any failure there is logged and
the entry is saved without a tip.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import entry_drafts, ledger_entries
from ava.content.tip_tables import chat_tips
from ava.entries.chat_tip_kinds import TIP_ORDER, ChatTip
from ava.entries.chat_tip_uses import tips_in_use
from ava.request.owners import owner_today

logger = logging.getLogger(__name__)

FIRST_SAVE_WITH_A_TIP: Final = 3  # the first two saves are for getting started, untold
MOST_SHOWS_OF_A_TIP: Final = 2
DAYS_BEFORE_A_TIP_AGAIN: Final = timedelta(days=30)


@dataclass(frozen=True)
class SavedMoment:
    """What the save knows about itself when a tip may follow it."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None  # None: the person's own entry
    was_changed: bool  # corrected before or while saving
    offered: frozenset[ChatTip]  # what the chat can show; none from the web


def may_show_again(days_shown: list[date], today: date) -> bool:
    """A tip shown fewer than twice, and not within the last 30 days."""
    if len(days_shown) >= MOST_SHOWS_OF_A_TIP:
        return False
    return not days_shown or today - max(days_shown) >= DAYS_BEFORE_A_TIP_AGAIN


async def _saved_entries(connection: AsyncConnection, user_id: uuid.UUID) -> int:
    counted = select(func.count()).where(ledger_entries.c.user_id == user_id)
    return (await connection.execute(counted)).scalar_one()


async def _has_waiting_draft(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    # The one being saved is already claimed (deleted), so any row left is another.
    waiting = select(entry_drafts.c.draft_id).where(entry_drafts.c.user_id == user_id).limit(1)
    return (await connection.execute(waiting)).first() is not None


async def _days_shown(connection: AsyncConnection, user_id: uuid.UUID) -> dict[ChatTip, list[date]]:
    rows = await connection.execute(
        select(chat_tips.c.tip, chat_tips.c.shown_on).where(chat_tips.c.user_id == user_id)
    )
    shown: dict[ChatTip, list[date]] = {}
    for tip, shown_on in rows:
        shown.setdefault(ChatTip(tip), []).append(shown_on)
    return shown


async def _next_tip(
    connection: AsyncConnection, moment: SavedMoment, today: date
) -> ChatTip | None:
    shown = await _days_shown(connection, moment.user_id)
    in_use = await tips_in_use(connection, moment.user_id, datetime.now(UTC))
    for tip in TIP_ORDER:
        if (
            tip in moment.offered
            and tip not in in_use
            and may_show_again(shown.get(tip, []), today)
        ):
            return tip
    return None


async def _remember(
    connection: AsyncConnection, user_id: uuid.UUID, tip: ChatTip, today: date
) -> bool:
    """Keeps today's tip; False when the person already had one today, in either chat."""
    kept = await connection.execute(
        insert(chat_tips)
        .values(user_id=user_id, shown_on=today, tip=tip, shown_at=datetime.now(UTC))
        .on_conflict_do_nothing(index_elements=[chat_tips.c.user_id, chat_tips.c.shown_on])
        .returning(chat_tips.c.user_id)
    )
    return kept.first() is not None


async def _chosen_tip(connection: AsyncConnection, moment: SavedMoment) -> ChatTip | None:
    if await _saved_entries(connection, moment.user_id) < FIRST_SAVE_WITH_A_TIP:
        return None
    if await _has_waiting_draft(connection, moment.user_id):
        return None
    today = await owner_today(connection, moment.user_id)
    tip = await _next_tip(connection, moment, today)
    if tip is None or not await _remember(connection, moment.user_id, tip, today):
        return None
    return tip


async def tip_after_save(connection: AsyncConnection, moment: SavedMoment) -> ChatTip | None:
    """The tip to add under this save, kept as shown; None for most saves."""
    if moment.business_id is not None or moment.was_changed or not moment.offered:
        return None
    try:
        async with connection.begin_nested():
            return await _chosen_tip(connection, moment)
    except Exception:
        # Anything at all: a tip is never worth a save. The savepoint is rolled back.
        logger.exception("no tip after this save: choosing one failed")
        return None
