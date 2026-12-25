"""Entries on WhatsApp (D69): a draft's card, then typed words instead of Telegram's buttons.

"kopi 35rb" gets the same card as on Telegram (src/bot/layout.py), with the words under it:
"ya" saves, "ubah" drops it to be written again, "batal" drops it. When Yosan can't tell the
amount, it lists the choices and a number picks one (conversation.py reads the number). A
photo with a caption drafts its entry and is fetched from WAHA only when the draft is saved,
then attached as on Telegram.
Nothing is saved without "ya". Photos never go to a model (Ava stores them sealed, D18).
"""

import logging
from collections.abc import Mapping

import httpx

from ava_client import JsonObject, Upload
from bot import layout, replies
from bot.card_entry import CardEntry, card_entry_of
from whatsapp.chat_state import OpenDraft, Photo
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage, MediaUnavailableError
from whatsapp.words import Word

log = logging.getLogger(__name__)
SHOWN_STATUSES = ("draft", "choose_amount")


def _photo_of(message: IncomingMessage) -> Photo | None:
    return Photo(message.chat_id, message.message_id) if message.has_media else None


def _choices(entry: CardEntry, voice: Voice) -> str:
    amounts = [
        f"{number}. {replies.money(amount, entry.currency)}"
        for number, amount in enumerate(entry.amount_choices, start=1)
    ]
    return "\n".join([voice.own.pick_amount, *amounts])


def _card(draft: Mapping[str, object], entry: CardEntry, voice: Voice) -> str:
    card = as_whatsapp(layout.draft_card(draft, voice.bot))
    if entry.amount_minor is None:
        return f"{card}\n{_choices(entry, voice)}"
    words = voice.own.draft_words.format(
        yes=voice.word(Word.YES), edit=voice.word(Word.EDIT), cancel=voice.word(Word.CANCEL)
    )
    return f"{card}\n\n{words}"


def _why_not(draft: Mapping[str, object], voice: Voice) -> str | None:
    """Why a message has no draft, as the bot says it; None for nothing worth saying."""
    if draft.get("status") == "sensitive_number":
        return voice.bot.sensitive
    if draft.get("status") == "unreadable":
        return replies.unreadable_line(str(draft.get("why")), voice.bot)
    reasons = {
        "awaiting_approval": voice.bot.still_waiting,
        "rate_limited": voice.bot.slow_down,
        "frozen": voice.bot.frozen,  # paused at their request (D102)
    }
    return reasons.get(str(draft.get("reason")))


def shown_draft(
    context: ChatContext,
    user_id: str,
    draft: Mapping[str, object],
    voice: Voice,
    photo: Photo | None,
) -> list[str]:
    """The draft's card, kept as the person's open draft; or why there is none."""
    if draft.get("status") not in SHOWN_STATUSES:
        why = _why_not(draft, voice)
        return [why] if why else []
    entry = card_entry_of(draft)
    card = _card(draft, entry, voice)
    is_choosing = entry.amount_minor is None
    choices = entry.amount_choices if is_choosing else ()
    choices_text = _choices(entry, voice) if is_choosing else ""
    plain = layout.draft_card(draft, voice.bot).render()[0]
    kept = OpenDraft(str(draft["draft_id"]), plain, choices, photo, choices_text)
    context.state.keep_draft(user_id, kept)
    return [card]


def name_wait_reply(
    context: ChatContext, user_id: str, draft: Mapping[str, object], typed: str, voice: Voice
) -> list[str] | None:
    """D112: a bare amount is asked its name, the line Telegram sends; None for any other
    answer. The open draft before it is forgotten, as a newer draft would replace it, so
    "ya" can't save the older one while Yosan waits for this name."""
    if draft.get("status") != "needs_name":
        context.state.take_name_question(user_id)
        return None
    context.state.take_draft(user_id)
    context.state.ask_for_name(user_id)
    return [replies.name_question(typed, voice.bot, lambda text: f"*{text}*")]


async def cancel_name_wait(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """ "batal" while a bare amount waits for its name: Ava drops it. The amount isn't kept
    whatever Ava answers (its wait may have just run out), so the reply is the same."""
    await context.client.draft(user_id, voice.word(Word.CANCEL), CHANNEL)
    return [voice.bot.name_wait_cancelled]


async def photo_entry(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    if message.text is None:
        return [voice.bot.photo_needs_caption]
    draft = await context.client.draft(user_id, message.text, CHANNEL)
    return shown_draft(context, user_id, draft, voice, _photo_of(message))


async def pick_amount(
    context: ChatContext, user_id: str, number: int, open_draft: OpenDraft, voice: Voice
) -> list[str]:
    amount = open_draft.amount_choices[number - 1]
    changed = await context.client.change_draft(
        user_id, open_draft.draft_id, {"amount_minor": amount}
    )
    if changed.get("status") not in SHOWN_STATUSES:
        return [as_whatsapp(layout.gone_card(changed, voice.bot))]
    return shown_draft(context, user_id, changed, voice, open_draft.photo)


async def save(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    open_draft = context.state.take_draft(user_id)
    if open_draft is None:
        return [voice.own.nothing_open]
    entry = await context.client.confirm(user_id, open_draft.draft_id)
    if entry.get("status") != "saved":
        return [as_whatsapp(layout.gone_card(entry, voice.bot))]
    if open_draft.photo is None:
        return [as_whatsapp(layout.saved_card(entry, False, voice.bot))]
    is_attached = await _attach(context, user_id, entry, open_draft.photo)
    card = as_whatsapp(layout.saved_card(entry, is_attached, voice.bot))
    if is_attached:
        return [card]
    if not voice.has_web_link:
        return [card, voice.own.photo_not_attached_no_web]
    return [card, voice.own.photo_not_attached.format(web=voice.word(Word.WEB))]


async def _attach(context: ChatContext, user_id: str, entry: JsonObject, photo: Photo) -> bool:
    """Fetches the photo from WAHA and attaches it; False when either fails. The entry stays
    saved either way: losing a record is worse than losing its photo."""
    try:
        media = await context.gateway.download_media(photo.chat_id, photo.message_id)
        upload = Upload(media.content, content_type=media.content_type)
        response = await context.client.attach(user_id, entry, upload)
    except (MediaUnavailableError, httpx.HTTPError) as error:
        log.warning("whatsapp_photo_failed error_type=%s", type(error).__name__)
        return False
    return response.is_success


async def drop(context: ChatContext, user_id: str, voice: Voice, is_rewrite: bool) -> list[str]:
    """ "batal" drops the newest draft, or a bare amount waiting for its name (D112); "ubah"
    drops the draft too, and asks for the entry again."""
    if not is_rewrite and context.state.take_name_question(user_id):
        return await cancel_name_wait(context, user_id, voice)
    open_draft = context.state.take_draft(user_id)
    if open_draft is None:
        return [voice.own.nothing_open]
    dropped = await context.client.discard(user_id, open_draft.draft_id)
    if dropped.get("status") != "discarded":
        return [as_whatsapp(layout.gone_card(dropped, voice.bot))]
    if is_rewrite:
        return [voice.own.write_again]
    return [as_whatsapp(layout.not_saved_card(open_draft.card, voice.bot))]
