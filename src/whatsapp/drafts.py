"""Entries on WhatsApp (D69): a draft's card, then typed words instead of Telegram's buttons.

"kopi 35rb" gets the same card as on Telegram (src/bot/layout.py), with the words under it:
"ya" saves, "ubah" changes it (draft_editing.py, D109), "batal" drops it. When Yosan can't
tell the amount, it lists the choices and a number picks one (conversation.py reads it). A
photo with a caption drafts its entry and is fetched from WAHA only when the draft is saved,
then attached as on Telegram.
Nothing is saved without "ya". Photos never go to a model (Ava stores them sealed, D18).
"""

import logging
from collections.abc import Mapping
from typing import Final, cast

import httpx

from ava.metadata.vocabulary import EntryDirection, HoldingKind, HoldingSide
from ava.parsing.amount import Currency
from ava.parsing.holdings import HoldingRead, read_holding
from ava_client import JsonObject, Upload
from bot import layout, replies
from bot.card_entry import CardEntry, card_entry_of
from bot.waiting_photos import is_shown
from whatsapp import name_wait, replaced_draft
from whatsapp.chat_state import OpenDraft, Photo
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage, MediaUnavailableError
from whatsapp.name_wait import Sent
from whatsapp.words import Word

log = logging.getLogger(__name__)


def _photo_of(message: IncomingMessage) -> Photo | None:
    return Photo(message.chat_id, message.message_id) if message.has_media else None


def amount_choices_text(choices: tuple[int, ...], currency: str, voice: Voice) -> str:
    """ "Reply with its number:" and the amounts, numbered."""
    amounts = [
        f"{number}. {replies.money(amount, currency)}"
        for number, amount in enumerate(choices, start=1)
    ]
    return "\n".join([voice.own.pick_amount, *amounts])


def _category_choices(draft: Mapping[str, object]) -> tuple[str, ...]:
    """The categories Ava offers this draft (built-ins, the person's own, the catch-all
    last), the list "ubah" numbers."""
    choices = draft.get("category_choices")
    if not isinstance(choices, list):
        return ()
    # isinstance can only say list, not what it holds; each name is read as text below.
    names = cast("list[object]", choices)
    return tuple(str(name) for name in names)


def _card(draft: Mapping[str, object], entry: CardEntry, voice: Voice) -> str:
    card = as_whatsapp(layout.draft_card(draft, voice.bot))
    if entry.amount_minor is None:
        return f"{card}\n{amount_choices_text(entry.amount_choices, entry.currency, voice)}"
    return f"{card}\n\n{draft_words(voice)}"


def draft_words(voice: Voice) -> str:
    """The line under a draft's card: how to save, change or drop it."""
    return voice.own.draft_words.format(
        yes=voice.word(Word.YES), edit=voice.word(Word.EDIT), cancel=voice.word(Word.CANCEL)
    )


def _why_not(draft: Mapping[str, object], voice: Voice) -> str | None:
    """Why a message has no draft, as the bot says it; None for nothing worth saying."""
    if isinstance(draft.get("detail"), list):  # FastAPI's 422 for a request Ava can't take
        return voice.own.not_read  # never silence, whatever the reason (bug hunt 115)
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
    sent: Sent,
) -> list[str]:
    """The draft's card, kept as the person's open draft; a bare amount's name question
    (D112), so one never goes unanswered; or why there is none."""
    waiting = name_wait.reply_to_wait(context, user_id, draft, sent, voice)
    if waiting is not None:
        return waiting
    photo = name_wait.take_photo(context, user_id, draft, sent)
    if not is_shown(draft):
        why = _why_not(draft, voice)
        return [why] if why else []
    entry = card_entry_of(draft)
    context.state.keep_draft(user_id, _open_draft(draft, entry, photo, voice))
    return [_card(draft, entry, voice)]


async def shown_new_draft(
    context: ChatContext,
    user_id: str,
    draft: Mapping[str, object],
    voice: Voice,
    sent: Sent,
) -> list[str]:
    """shown_draft for a new message's draft: when it takes the place of an open draft that
    is still unsaved, its first reply says so (D116)."""
    older = context.state.drafts.get(user_id)
    shown = shown_draft(context, user_id, draft, voice, sent)
    return await replaced_draft.noted(context, user_id, older, shown, voice)


def _open_draft(
    draft: Mapping[str, object], entry: CardEntry, photo: Photo | None, voice: Voice
) -> OpenDraft:
    """What the chat keeps of a shown draft: what "ya", "ubah" and a picked number act on."""
    is_choosing = entry.amount_minor is None
    choices = entry.amount_choices if is_choosing else ()
    choices_text = amount_choices_text(choices, entry.currency, voice) if is_choosing else ""
    plain = layout.draft_card(draft, voice.bot).render()[0]
    return OpenDraft(
        str(draft["draft_id"]),
        plain,
        choices,
        photo,
        choices_text,
        name=entry.transaction_name,
        amount_minor=entry.amount_minor,
        # Ava sends only the values these name, so an unknown one is a broken answer and
        # raises here, at the edge, rather than when the draft is edited. A shown draft
        # always has a direction: the spending fallback only satisfies the type.
        currency=Currency(entry.currency),
        direction=EntryDirection(entry.direction or EntryDirection.SPENDING),
        category_choices=_category_choices(draft),
    )


# What a person keeps as owned and never spends in one go: the only holdings told assets
# aren't on WhatsApp yet. Everything else read_holding finds is everyday spending too, and
# goes on as it did in 1.0: a loan's instalment ("cicilan rumah 3jt", "kpr 5jt"), a debt
# ("hutang budi 100rb"), a price in another currency ("lunch 15 usd", which gets the
# "rupiah and yen only" line), a top-up ("gopay 200rb"), cash, a vehicle, money lent.
OWNED_SAVINGS_KINDS: Final = frozenset(
    {HoldingKind.SAVINGS, HoldingKind.BONDS, HoldingKind.GOLD, HoldingKind.SILVER,
     HoldingKind.PROPERTY}
)  # fmt: skip


def holding_reply(text: str, voice: Voice) -> list[str] | None:
    """Assets aren't on WhatsApp yet, so savings with an amount ("tabungan bca 15jt",
    "emas 10 gram"), read as Telegram's offer_holding reads it, are told so: drafted, they
    became spending (bug 134). It's a fixed reply, with no Ask call. "beli emas 1jt"
    (ASK_KIND) could be spending, and a holding word with no amount may be a question, so
    both go on as before, as does every kind outside OWNED_SAVINGS_KINDS. None: answered
    as before."""
    read = read_holding(text)
    if not isinstance(read, HoldingRead) or read.amount_minor is None:
        return None
    if read.side != HoldingSide.OWNED or read.kind not in OWNED_SAVINGS_KINDS:
        return None
    return [voice.own.holding_not_on_whatsapp]


async def draft_from(context: ChatContext, user_id: str, message: IncomingMessage) -> JsonObject:
    """The message read as an entry: Ava's draft, `not_an_entry` for a question, or
    PHOTO_LOST for a name whose amount's photo a restart lost (name_wait.drop_if_photo_lost)."""
    assert message.text is not None  # the caller checked
    key = message.request_key("draft")  # a retried message gets its first draft back
    draft = await context.client.draft(
        user_id, message.text, CHANNEL, idempotency_key=key, has_photo=message.has_media
    )
    return await name_wait.drop_if_photo_lost(context, user_id, draft, message.has_media)


async def photo_entry(
    context: ChatContext, user_id: str, message: IncomingMessage, voice: Voice
) -> list[str]:
    if message.text is None:
        return [voice.bot.photo_needs_caption]
    holding = holding_reply(message.text, voice)
    if holding is not None:
        return holding
    draft = await draft_from(context, user_id, message)
    if draft.get("status") == "not_an_entry":  # "simpan" alone: which entry is the photo of?
        return [_caption_hint(context, user_id, voice)]
    sent = Sent(_photo_of(message), message.text)
    return await shown_new_draft(context, user_id, draft, voice, sent)


def _caption_hint(context: ChatContext, user_id: str, voice: Voice) -> str:
    """A caption that is no entry. While an amount waits for its name with no card open,
    1.0's "still waiting for its name", which "ya" or "simpan" on a photo got before bug
    131's fix stopped reading captions as words; otherwise, write the entry."""
    is_naming = context.state.drafts.get(user_id) is None and name_wait.is_name_asked(
        context, user_id
    )
    return name_wait.name_hint(voice) if is_naming else voice.bot.photo_needs_caption


async def pick_amount(
    context: ChatContext, user_id: str, number: int, open_draft: OpenDraft, voice: Voice
) -> list[str]:
    amount = open_draft.amount_choices[number - 1]
    changed = await context.client.change_draft(
        user_id, open_draft.draft_id, {"amount_minor": amount}
    )
    if not is_shown(changed):
        return [as_whatsapp(layout.gone_card(changed, voice.bot))]
    return shown_draft(context, user_id, changed, voice, Sent(open_draft.photo))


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


async def drop(context: ChatContext, user_id: str, voice: Voice, key: str) -> list[str]:
    """ "batal" drops the newest draft, when no edit is open on it (D109); with no card open,
    a bare amount Ava keeps waiting for its name (D112)."""
    open_draft = context.state.take_draft(user_id)
    if open_draft is None:
        cancelled = await name_wait.cancel_in_ava(context, user_id, voice, key)
        return _cancelled_in_ava(cancelled, voice)
    dropped = await context.client.discard(user_id, open_draft.draft_id)
    if dropped.get("status") != "discarded":
        return [as_whatsapp(layout.gone_card(dropped, voice.bot))]
    return [as_whatsapp(layout.not_saved_card(open_draft.card, voice.bot))]


def _cancelled_in_ava(answer: Mapping[str, object], voice: Voice) -> list[str]:
    """Ava's answer to a "batal" sent for a wait it may keep: cancelled, refused (frozen,
    limited), or nothing waiting."""
    if answer.get("status") == "name_cancelled":
        return [voice.bot.name_wait_cancelled]
    why = _why_not(answer, voice)
    return [why] if why else [voice.own.nothing_open]
