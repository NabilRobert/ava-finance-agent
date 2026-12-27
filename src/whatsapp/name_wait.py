"""A bare amount on WhatsApp (D112): Yosan asks what it was for, and the next message names it.

Ava keeps the wait (ava/entries/name_wait.py), so it holds across a restart of this service
and for a wait begun on Telegram or the web. This module words Ava's answers, and keeps a
captioned photo with the wait it came with (bot/waiting_photos.py), since WAHA's photo is
fetched only on "ya". That photo lives only in memory: Ava keeps a marker of it, so a name
that comes after a restart is told the photo was lost instead of saving without it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ava_client import JsonObject
from bot import replies
from bot.people import keep_newest
from bot.waiting_photos import NAME_WAIT_SECONDS, is_shown
from whatsapp.chat_state import MAX_PEOPLE, Photo
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.words import Word

BOLD_MARK: Final = "*"
# WhatsApp's formatting marks, none of which can be escaped: typed around an amount, they
# would turn the question's own bold, italics or strike-through inside out.
FORMATTING_MARKS: Final = ("```", "*", "_", "~")
# Not one of Ava's statuses: this service's own, for a named wait whose photo it lost.
type OwnStatus = Literal["photo_lost"]
PHOTO_LOST: Final[OwnStatus] = "photo_lost"


@dataclass(frozen=True)
class Sent:
    """What a draft came from: the photo it keeps, and the message Ava read (None for a
    change to an open draft, which never waits for a name)."""

    photo: Photo | None = None
    typed: str | None = None


def _bold(text: str) -> str:
    return f"{BOLD_MARK}{text}{BOLD_MARK}"


def without_formatting_marks(typed: str) -> str:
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
    if status == PHOTO_LOST:
        forget_name_asked(context, user_id)  # the wait went with its photo
        return [voice.own.photo_lost]
    if status == "name_cancelled":
        context.state.waiting_photos.drop(user_id)
        forget_name_asked(context, user_id)
        return [voice.bot.name_wait_cancelled]
    if status != "needs_name":
        if is_shown(draft):  # named, or replaced by a whole entry: Ava's wait is over
            forget_name_asked(context, user_id)
        return None
    keep_newest(context.state.names_asked, user_id, context.state.clock(), MAX_PEOPLE)
    context.state.take_draft(user_id)
    context.state.assets.holdings.pop(user_id, None)
    context.state.forget_edit(user_id)
    if sent.photo is None:
        context.state.waiting_photos.drop(user_id)  # an older wait was replaced
    else:
        context.state.waiting_photos.keep(user_id, draft, sent.photo, context.state.clock())
    typed = sent.typed or ""
    return [replies.name_question(typed, voice.bot, _bold, without_formatting_marks)]


def take_photo(
    context: ChatContext, user_id: str, draft: Mapping[str, object], sent: Sent
) -> Photo | None:
    """The photo a shown draft keeps: its own, or the waiting one when this draft is the wait
    it came with, now named. A change to an open draft (no `typed`) leaves the wait alone."""
    if sent.typed is None:
        return sent.photo
    now = context.state.clock()
    waiting = context.state.waiting_photos.take_for(user_id, draft, now)
    if waiting is None:
        waiting = _photo_on_card(context, user_id, draft)
    return sent.photo if sent.photo is not None else waiting


def _photo_on_card(context: ChatContext, user_id: str, draft: Mapping[str, object]) -> Photo | None:
    """The photo the open card already holds when it is this draft: WAHA sent the name again
    after its first handling failed late, so the waiting photo already moved to the card.
    None when no card is open, it is another draft, or it has no photo."""
    open_draft = context.state.drafts.get(user_id)
    if open_draft is None or open_draft.draft_id != str(draft.get("draft_id")):
        return None
    return open_draft.photo


async def drop_if_photo_lost(
    context: ChatContext, user_id: str, draft: JsonObject, has_own_photo: bool
) -> JsonObject:
    """Ava's answer as it is, unless it names a wait whose photo this service no longer keeps
    (a restart emptied its memory): then the draft is dropped in Ava, as "batal" drops a card,
    and PHOTO_LOST is answered. Shown, its "ya" would save the entry without its receipt. A
    message with a photo of its own (`has_own_photo`) keeps that one, so loses nothing."""
    if has_own_photo or draft.get("photo_was_waiting") is not True:
        return draft
    if context.state.waiting_photos.holds_for(user_id, draft, context.state.clock()):
        return draft
    if _photo_on_card(context, user_id, draft) is not None:
        return draft  # a repeat of the name: its card took the photo the first time
    context.state.waiting_photos.drop(user_id)  # Ava's wait is over: any photo kept is stale
    await context.client.discard(user_id, str(draft["draft_id"]))
    return {"status": PHOTO_LOST}


async def cancel_in_ava(context: ChatContext, user_id: str, voice: Voice, key: str) -> JsonObject:
    """ "batal" with no card open here: the wait may live only in Ava, begun before a restart
    or on another channel, so Ava is asked to end it; drafts.drop words its answer. `key` is
    the message's own, so WAHA's retry gets "cancelled" again, not "nothing open"."""
    context.state.waiting_photos.drop(user_id)
    forget_name_asked(context, user_id)
    cancel = voice.word(Word.CANCEL)
    return await context.client.draft(user_id, cancel, CHANNEL, idempotency_key=key)


def is_name_asked(context: ChatContext, user_id: str) -> bool:
    """Whether Yosan asked this person for an amount's name within Ava's wait. A restart
    forgets it: "ubah" then gets the usual "nothing open", and the wait still holds."""
    asked_at = context.state.names_asked.get(user_id)
    return asked_at is not None and context.state.clock() - asked_at < NAME_WAIT_SECONDS


def forget_name_asked(context: ChatContext, user_id: str) -> None:
    context.state.names_asked.pop(user_id, None)


def name_hint(voice: Voice) -> str:
    """ "ubah" or "ya" while an amount waits for its name: no card yet, so how to name it,
    and "batal" as the way out."""
    return voice.own.name_still_waiting.format(cancel=voice.word(Word.CANCEL))
