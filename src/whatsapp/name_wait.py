"""A bare amount on WhatsApp (D112): Yosan asks what it was for, and the next message names it.

Ava keeps the wait (ava/entries/name_wait.py), so it holds across a restart of this service
and for a wait begun on Telegram or the web. This module only words Ava's answers, and keeps
a captioned photo with the amount it waits with, since WAHA's photo is fetched only on "ya".
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava.parsing.message import read_message
from bot import replies
from whatsapp.chat_state import Photo
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.words import Word

SHOWN_STATUSES: Final = frozenset({"draft", "choose_amount"})
# Ava's answers that end a waiting amount: named, cancelled, replaced by a new bare amount,
# or ended by a message with its own amount. Small talk ("not_an_entry") leaves it waiting.
WAIT_ENDING_STATUSES: Final = SHOWN_STATUSES | {"needs_name", "name_cancelled", "unreadable"}
BOLD_MARK: Final = "*"


@dataclass(frozen=True)
class Sent:
    """What a draft came from: the photo it keeps, and the message Ava read (None for a
    change to an open draft, which never waits for a name)."""

    photo: Photo | None = None
    typed: str | None = None


def _bold(text: str) -> str:
    return f"{BOLD_MARK}{text}{BOLD_MARK}"


def _without_bold_marks(typed: str) -> str:
    """WhatsApp has no escape for its bold mark, so a typed "*" would end the bold early."""
    return typed.replace(BOLD_MARK, "")


def reply_to_wait(
    context: ChatContext,
    user_id: str,
    draft: Mapping[str, object],
    sent: Sent,
    voice: Voice,
) -> list[str] | None:
    """The name question for a bare amount, or the line for its cancelling; None for any other
    answer. The open card goes when Yosan asks, so "ya" can't save it while the name waits."""
    status = draft.get("status")
    if status == "name_cancelled":
        context.state.waiting_photos.pop(user_id, None)
        return [voice.bot.name_wait_cancelled]
    if status != "needs_name":
        return None
    context.state.take_draft(user_id)
    context.state.forget_edit(user_id)
    context.state.waiting_photos.pop(user_id, None)
    if sent.photo is not None:
        context.state.keep_waiting_photo(user_id, sent.photo)
    typed = sent.typed or ""
    return [replies.name_question(typed, voice.bot, _bold, _without_bold_marks)]


def photo_for(
    context: ChatContext, user_id: str, draft: Mapping[str, object], sent: Sent
) -> Photo | None:
    """The photo a shown draft keeps: its own, or the waiting amount's when the message named
    it. Ava names a wait only with a message that has no amount; one with an amount is an
    entry of its own."""
    if sent.typed is None or draft.get("status") not in WAIT_ENDING_STATUSES:
        return sent.photo
    waiting = context.state.waiting_photos.pop(user_id, None)
    if sent.photo is not None or draft.get("status") not in SHOWN_STATUSES:
        return sent.photo
    return waiting if read_message(sent.typed) is None else None


async def cancel_in_ava(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """ "batal" with no card open here: the wait may live only in Ava, begun before a restart
    or on another channel, so Ava is asked to end it and its answer is told."""
    answer = await context.client.draft(user_id, voice.word(Word.CANCEL), CHANNEL)
    if answer.get("status") != "name_cancelled":
        return [voice.own.nothing_open]
    context.state.waiting_photos.pop(user_id, None)
    return [voice.bot.name_wait_cancelled]
