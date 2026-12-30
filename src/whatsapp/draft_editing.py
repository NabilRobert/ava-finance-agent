"""Editing a draft on WhatsApp (D109): the typed form of Telegram's draft buttons.

1. "ubah" asks what to change, in the card's order (1 name, 2 amount, 3 category), with the
   draft's categories numbered. The draft stays; it used to be dropped (D69).
2. The next message is the edit (edit_reading.py). It changes the draft through the same
   route Telegram's buttons use (PATCH /v1/entries/drafts/{id}) and the card comes back
   with "ya", "ubah" and "batal", and a line saying the edit is still open and "ya" saves.
   Right after, a second numbered edit or a bare amount still edits, so two quick fixes
   both land; anything else is read as usual.
3. An unclear amount brings the numbered amount choice; a category that doesn't exist is
   offered, and "ya" makes it as Telegram's "➕ Kategori baru" does (own_categories.py).

The way out matches Telegram, where the card keeps its buttons while Yosan waits for a typed
answer: "ya" saves the draft as it stands, and "batal" ends the edit and shows the card
unchanged. Only with no edit open does "batal" drop the draft. Each edit stays open 10
minutes (chat_state.py); a photo, a new draft or saving ends it.
"""

from dataclasses import dataclass, replace
from typing import Final

from ava.request.fields import MAX_ENTRY_NAME_CHARS
from ava_client import DraftChanges, JsonObject
from bot import layout
from bot.card_entry import card_entry_of
from bot.category_lines import CATEGORY_LINES
from bot.frozen import Frozen
from bot.own_categories import (
    MENDED_BY_ANOTHER_NAME,
    SENSITIVE,
    CategoryRefusal,
    filed_line,
    made_or_existing,
)
from bot.waiting_photos import is_shown
from whatsapp import drafts, name_wait
from whatsapp.chat_state import DraftEditing, OpenDraft
from whatsapp.context import ChatContext, Voice
from whatsapp.edit_lines import EDIT_LINES, EditLines
from whatsapp.edit_reading import EditProblem, EditReading, is_quick_fix, read_edit
from whatsapp.formatting import as_whatsapp
from whatsapp.name_wait import Sent
from whatsapp.words import Word

DRAFT_WORDS: Final = (Word.YES, Word.EDIT, Word.CANCEL)
# Problems answered with the category list under them, to pick from again.
LIST_AGAIN: Final[tuple[EditProblem, ...]] = ("no_category", "off_list")


@dataclass(frozen=True)
class Unchanged:
    """Ava didn't change the draft, and the reply that says why: it was saved, dropped or ran
    out meanwhile, or the change was refused."""

    reply: list[str]


@dataclass(frozen=True)
class EditTurn:
    """One message that answers an open edit."""

    context: ChatContext
    user_id: str
    editing: DraftEditing
    open_draft: OpenDraft
    voice: Voice

    def keep_editing(
        self, offered_category: str | None = None, is_follow_up: bool | None = None
    ) -> None:
        """Keeps the edit open, timed from now, with this category offered (None: none);
        `is_follow_up` None keeps it as it was."""
        follow_up = self.editing.is_follow_up if is_follow_up is None else is_follow_up
        kept = replace(
            self.editing,
            asked_at=self.context.state.clock(),
            offered_category=offered_category,
            is_follow_up=follow_up,
        )
        self.context.state.ask_edit(self.user_id, kept)

    async def change(self, changes: DraftChanges) -> JsonObject | Unchanged:
        """The draft changed by Ava, or Unchanged. A refused name keeps the draft and the
        edit open for another try; a gone draft forgets both. No changes at all reads the
        draft as it stands."""
        changed = await self.context.client.change_draft(
            self.user_id, self.open_draft.draft_id, changes
        )
        if is_shown(changed):
            return changed
        if changed.get("status") == SENSITIVE:
            self.keep_editing()
            return Unchanged([self.voice.bot.sensitive])
        self.context.state.take_draft(self.user_id)
        self.context.state.forget_edit(self.user_id)
        return Unchanged([as_whatsapp(layout.gone_card(changed, self.voice.bot, self.voice.chat))])

    def shown(self, changed: JsonObject) -> list[str]:
        """The changed draft's card, kept as the open draft with its photo."""
        return drafts.shown_draft(
            self.context, self.user_id, changed, self.voice, Sent(self.open_draft.photo)
        )


def _lines(voice: Voice) -> EditLines:
    return EDIT_LINES[voice.language]


def _category_list(categories: tuple[str, ...], voice: Voice) -> str:
    lines = _lines(voice)
    numbered = [f"{number}. {name}" for number, name in enumerate(categories, start=1)]
    return "\n".join([lines.categories, *numbered, lines.new_category])


async def answer_draft_word(
    context: ChatContext, user_id: str, word: Word, voice: Voice, key: str
) -> list[str]:
    """ "ubah" asks what to change; "batal" ends an edit, or drops the draft when none is
    open; "ya" makes an offered category, or saves the draft. While a bare amount waits for
    its name there is no card yet, so "ubah" and "ya" say how to name it (D112)."""
    open_draft = context.state.drafts.get(user_id)
    is_naming = open_draft is None and name_wait.is_name_asked(context, user_id)
    if is_naming and word is not Word.CANCEL:
        return [name_wait.name_hint(voice)]
    if word is Word.EDIT:
        return _ask_what_to_change(context, user_id, voice)
    return await _yes_or_cancel(context, user_id, word, voice, key)


async def _yes_or_cancel(
    context: ChatContext, user_id: str, word: Word, voice: Voice, key: str
) -> list[str]:
    editing = context.state.editing_of(user_id)
    open_draft = context.state.drafts.get(user_id)
    # Right after an edit the card is back with its words: "batal" and "ya" mean what it says.
    if editing is None or editing.is_follow_up or open_draft is None:
        if word is Word.CANCEL:
            return await drafts.drop(context, user_id, voice, key)
        return await _save(context, user_id, voice)
    turn = EditTurn(context, user_id, editing, open_draft, voice)
    if word is Word.CANCEL:
        return await _leave_unchanged(turn)
    if editing.offered_category is not None:
        return await _make_category(turn, editing.offered_category)
    return await _save(context, user_id, voice)


async def _save(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    """ "ya" saves the draft; while its amount is being picked, the choices come again.
    An edit's unclear amount leaves Ava's draft with its old one, which "ya" would save."""
    waiting = context.state.drafts.get(user_id)
    if waiting is not None and waiting.amount_choices:
        return [waiting.choices_text]
    return await drafts.save(context, user_id, voice)


def _ask_what_to_change(context: ChatContext, user_id: str, voice: Voice) -> list[str]:
    open_draft = context.state.drafts.get(user_id)
    if open_draft is None:
        return [voice.own.nothing_open]
    categories = open_draft.category_choices
    asked = DraftEditing(open_draft.draft_id, context.state.clock(), categories)
    context.state.ask_edit(user_id, asked)
    ask = _lines(voice).ask.format(cancel=voice.word(Word.CANCEL))
    return [f"{ask}\n\n{_category_list(categories, voice)}"]


async def reply_in_edit(
    context: ChatContext, user_id: str, text: str, voice: Voice
) -> list[str] | None:
    """The answer to a message while a draft is edited. None with no edit open, or for a
    message right after an edit that isn't a quick fix: that one is read as usual."""
    editing = context.state.editing_of(user_id)
    open_draft = context.state.drafts.get(user_id)
    if editing is None or open_draft is None:
        return None
    currency = open_draft.currency
    if editing.is_follow_up and not is_quick_fix(text, currency):
        context.state.forget_edit(user_id)
        return None
    turn = EditTurn(context, user_id, editing, open_draft, voice)
    reading = read_edit(text, currency, editing.categories)
    if not isinstance(reading, EditReading):
        turn.keep_editing()
        return [_problem_line(reading, text, turn)]
    if reading.amount_choices:
        return await _choose_amount(turn, reading)
    if reading.new_category is not None:
        return await _offer_category(turn, reading)
    return await _changed(turn, reading.changes)


def _problem_line(problem: EditProblem, text: str, turn: EditTurn) -> str:
    voice, lines = turn.voice, _lines(turn.voice)
    said = {
        "empty_name": lines.empty_name,
        "long_name": voice.bot.name_not_read.format(max_chars=MAX_ENTRY_NAME_CHARS),
        "amount_not_read": voice.bot.amount_not_read,
        "no_category": lines.no_category,
        "off_list": lines.off_list.format(number=text.split()[-1]),
        "not_read": lines.not_read.format(cancel=voice.word(Word.CANCEL)),
    }[problem]
    if problem not in LIST_AGAIN:
        return said
    return f"{said}\n\n{_category_list(turn.editing.categories, voice)}"


async def _changed(turn: EditTurn, changes: DraftChanges) -> list[str]:
    """The draft changed and its card shown again, saying the edit is still open and how
    to save; a quick fix may follow."""
    changed = await turn.change(changes)
    if isinstance(changed, Unchanged):
        return changed.reply
    card = turn.shown(changed)
    turn.keep_editing(is_follow_up=True)
    return [*card[:-1], _still_open(card[-1], turn.voice)] if card else card


def _still_open(card: str, voice: Voice) -> str:
    """The card with its usual reply line swapped for the edit's, so it names one way to
    save, not two (bug hunt 115)."""
    still_open = _lines(voice).still_open.format(yes=voice.word(Word.YES))
    words = drafts.draft_words(voice)
    if card.endswith(words):
        return card.removesuffix(words) + still_open
    return f"{card}\n\n{still_open}"


async def _choose_amount(turn: EditTurn, reading: EditReading) -> list[str]:
    """The rest of the edit kept, then the amounts to pick from by number, as for a new
    draft whose amount was unclear (conversation.py reads the number)."""
    name = turn.open_draft.name
    if reading.changes:
        changed = await turn.change(reading.changes)
        if isinstance(changed, Unchanged):
            return changed.reply
        name = card_entry_of(changed).transaction_name  # a new draft's line names it so (D116)
    text = drafts.amount_choices_text(reading.amount_choices, turn.open_draft.currency, turn.voice)
    choices = reading.amount_choices
    choosing = replace(turn.open_draft, amount_choices=choices, choices_text=text, name=name)
    turn.context.state.keep_draft(turn.user_id, choosing)
    turn.context.state.forget_edit(turn.user_id)
    return [text]


async def _offer_category(turn: EditTurn, reading: EditReading) -> list[str]:
    """The rest of the edit kept, then the new category offered: "ya" makes it."""
    assert reading.new_category is not None  # the caller checked
    card: list[str] = []
    if reading.changes:
        changed = await turn.change(reading.changes)
        if isinstance(changed, Unchanged):
            return changed.reply
        card = turn.shown(changed)
    turn.keep_editing(offered_category=reading.new_category, is_follow_up=False)
    offer = _lines(turn.voice).offer_category.format(
        name=reading.new_category, yes=turn.voice.word(Word.YES)
    )
    return [*card, offer]


async def _make_category(turn: EditTurn, name: str) -> list[str]:
    """ "ya" to an offered category: made, or the existing one, and the draft filed there."""
    voice = turn.voice
    result = await made_or_existing(
        turn.context.client, turn.user_id, name, turn.open_draft.direction
    )
    if isinstance(result, str | Frozen):
        if result in MENDED_BY_ANOTHER_NAME:
            turn.keep_editing()  # "3" and another name mends it
        else:
            turn.context.state.forget_edit(turn.user_id)
        return [_refusal_line(result, voice)]
    filed_under, said = result
    told = filed_line(CATEGORY_LINES[voice.language], said, filed_under)
    return [told, *await _changed(turn, {"category": filed_under})]


def _refusal_line(reason: CategoryRefusal | Frozen, voice: Voice) -> str:
    """Why a new category wasn't made, as the bot says it."""
    if isinstance(reason, Frozen):
        return reason.line(voice.chat)
    category_lines = CATEGORY_LINES[voice.language]
    refusals: dict[CategoryRefusal, str] = {
        "bad_name": category_lines.bad_name,
        "sensitive_number": voice.bot.sensitive,
        "too_many": category_lines.too_many,
        "other_side": category_lines.other_side,
        "not_known": category_lines.bad_name,
    }
    return refusals[reason]


async def _leave_unchanged(turn: EditTurn) -> list[str]:
    """ "batal" during an edit: the edit ends and the draft is shown as it stands."""
    turn.context.state.forget_edit(turn.user_id)
    changed = await turn.change({})
    if isinstance(changed, Unchanged):
        return changed.reply
    return [_lines(turn.voice).unchanged, *turn.shown(changed)]
