"""The line a new draft's message carries when it takes the place of one left unsaved (D116).

WhatsApp's "ya" can only mean the newest draft (chat_state.py), so a second entry leaves the
first unsaved in Ava, where it runs out by itself. The new card, or the name question of a
bare amount, then names the older draft in one more line in the same message, so it costs no
reply.

The line must never say something false:
- only a real replacement counts: the open draft before the message is no longer the open
  draft after it. A picked amount, an "ubah" edit, a named bare amount and WAHA's retry of
  the same message show the same draft again; a refused entry leaves the card open;
- an entry's draft and a holding's count the same (D119): either can replace the other. A
  holding's draft lives only in this chat, so Ava, asked the same way, knows no outcome;
- the chat's memory only knows WhatsApp. The same draft sits in the person's Ask thread,
  where the web can save or turn it down, so Ava is asked first (`GET /v1/chat/drafts/{id}`,
  a read). Only "neither yet" gets the line, which covers a draft that ran out or was open
  when the account froze: it wasn't saved;
- when Ava can't say within LOOKUP_SECONDS, the card goes without the line: no line beats a
  false one. Nothing is asked when nothing was replaced.

A replaced holding's draft is dropped in Ava too (bug 148). Entry drafts run out after 7 days,
but holding drafts are kept until saved or dropped (v9), and once another draft takes its
place no "ya" or "batal" here can reach it: it would keep its name and amount for good.

Resending only the text of a draft with a receipt photo would lose the photo, so that line
asks for the photo again, with its caption.
"""

import asyncio
import logging
from typing import Final

from ava_client.holdings import Holdings
from bot import replies
from whatsapp.asset_state import OpenHolding
from whatsapp.chat_state import OpenDraft
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.name_wait import without_formatting_marks

MAX_NAME_CHARS: Final = 40  # a long name would bury the new card under the notice
NAME_AND_AMOUNT: Final = " · "  # as the card's own lines join their parts


LOOKUP_SECONDS: Final = 2.0  # a reply never waits long for a line it can do without

logger = logging.getLogger(__name__)


async def noted(
    context: ChatContext,
    user_id: str,
    older: OpenDraft | OpenHolding | None,
    texts: list[str],
    voice: Voice,
) -> list[str]:
    """`texts`, the first starting with the line naming `older` when this message's draft
    took its place and Ava says it is still unsaved."""
    if older is None or not texts or not _is_replaced(context, user_id, older):
        return texts
    if isinstance(older, OpenHolding):
        await _drop_in_ava(context, user_id, older)
        if older.amount is None:
            return texts  # its card asked to write it again: nothing was lost
    if not await _is_unsaved(context, user_id, older.draft_id):
        return texts
    return [f"{replaced_line(older, voice)}\n\n{texts[0]}", *texts[1:]]


def _is_replaced(context: ChatContext, user_id: str, older: OpenDraft | OpenHolding) -> bool:
    """Whether `older` is no longer the open draft: a new card took its place, or a bare
    amount's name question took it."""
    now_open = context.state.newest_draft(user_id)
    return now_open is None or now_open.draft_id != older.draft_id


async def _drop_in_ava(context: ChatContext, user_id: str, older: OpenHolding) -> None:
    """Drops the replaced holding's draft in Ava. A failure leaves it there, logged by its type
    alone: the new card still goes."""
    try:
        async with asyncio.timeout(LOOKUP_SECONDS):
            await Holdings(context.client, CHANNEL).discard(user_id, older.draft_id)
    except Exception as error:  # any failure only leaves the draft, logged the same way
        logger.warning("whatsapp_holding_discard_failed error_type=%s", type(error).__name__)


async def _is_unsaved(context: ChatContext, user_id: str, draft_id: str) -> bool:
    """Whether Ava says the draft was neither saved nor turned down, on any channel. False
    when it can't say in time."""
    try:
        async with asyncio.timeout(LOOKUP_SECONDS):
            outcome = await context.whatsapp.draft_outcome(user_id, draft_id)
    except Exception as error:  # any failure only loses the line, logged the same way
        logger.warning("whatsapp_draft_outcome_failed error_type=%s", type(error).__name__)
        return False
    return outcome is None


def replaced_line(older: OpenDraft | OpenHolding, voice: Voice) -> str:
    """The line naming `older`, asking for its photo again when it had one."""
    if isinstance(older, OpenDraft) and older.photo is not None:
        return voice.own.draft_replaced_with_photo.format(draft=_described(older))
    return voice.own.draft_replaced.format(draft=_described(older))


def _described(older: OpenDraft | OpenHolding) -> str:
    """ "kopi · Rp35.000" or "emas · 10 g"; the name alone while an amount was being chosen."""
    name = _shortened(without_formatting_marks(older.name))
    if isinstance(older, OpenHolding):
        return f"{name}{NAME_AND_AMOUNT}{older.amount}"
    if older.amount_minor is None or older.amount_choices:
        return name
    return f"{name}{NAME_AND_AMOUNT}{replies.money(older.amount_minor, older.currency)}"


def _shortened(name: str) -> str:
    """The name, its spaces evened out, cut to MAX_NAME_CHARS."""
    even = " ".join(name.split())
    if len(even) <= MAX_NAME_CHARS:
        return even
    return even[: MAX_NAME_CHARS - len(replies.SHORTENED)].rstrip() + replies.SHORTENED
