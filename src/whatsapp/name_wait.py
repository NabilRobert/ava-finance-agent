"""A bare amount on WhatsApp (D112): Yosan asks what it was for, and the next message names it.

Ava keeps the wait (ava/entries/name_wait.py), so it holds across a restart of this service
and for a wait begun on Telegram or the web. This module words Ava's answers, and keeps a
captioned photo with the wait it came with (bot/waiting_photos.py), since WAHA's photo is
fetched only on "ya".
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava_client import JsonObject
from bot import replies
from whatsapp.chat_state import Photo
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.words import Word

BOLD_MARK: Final = "*"
# WhatsApp's formatting marks, none of which can be escaped: typed around an amount, they
# would turn the question's own bold, italics or strike-through inside out.
FORMATTING_MARKS: Final = ("```", "*", "_", "~")


@dataclass(frozen=True)
class Sent:
    """What a draft came from: the photo it keeps, and the message Ava read (None for a
    change to an open draft, which never waits for a name)."""

    photo: Photo | None = None
    typed: str | None = None


def _bold(text: str) -> str:
    return f"{BOLD_MARK}{text}{BOLD_MARK}"


def _without_formatting_marks(typed: str) -> str:
    for mark in FORMATTING_MARKS:
        typed = typed.replace(mark, "")
    return typed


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
        context.state.waiting_photos.drop(user_id)
        return [voice.bot.name_wait_cancelled]
    if status != "needs_name":
        return None
    context.state.take_draft(user_id)
    context.state.forget_edit(user_id)
    if sent.photo is None:
        context.state.waiting_photos.drop(user_id)  # an older wait was replaced
    else:
        context.state.waiting_photos.keep(user_id, draft, sent.photo, context.state.clock())
    typed = sent.typed or ""
    return [replies.name_question(typed, voice.bot, _bold, _without_formatting_marks)]


def take_photo(
    context: ChatContext, user_id: str, draft: Mapping[str, object], sent: Sent
) -> Photo | None:
    """The photo a shown draft keeps: its own, or the waiting one when this draft is the wait
    it came with, now named. A change to an open draft (no `typed`) leaves the wait alone."""
    if sent.typed is None:
        return sent.photo
    now = context.state.clock()
    waiting = context.state.waiting_photos.take_for(user_id, draft, now)
    return sent.photo if sent.photo is not None else waiting


async def cancel_in_ava(context: ChatContext, user_id: str, voice: Voice, key: str) -> JsonObject:
    """ "batal" with no card open here: the wait may live only in Ava, begun before a restart
    or on another channel, so Ava is asked to end it; drafts.drop words its answer. `key` is
    the message's own, so WAHA's retry gets "cancelled" again, not "nothing open"."""
    context.state.waiting_photos.drop(user_id)
    cancel = voice.word(Word.CANCEL)
    return await context.client.draft(user_id, cancel, CHANNEL, idempotency_key=key)
