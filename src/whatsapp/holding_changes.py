"""Changing a holding's draft on WhatsApp (D119): the typed form of 🏷️ and ✏️ Keterangan.

"ubah" lists what can change. "1" and a kind's number or name picks the kind, one of the
person's own among them; a name that is no kind yet is offered, and "ya" makes it. "2" and
some text is the description. The card comes back with its words. A new name or amount is
the holding written again, as on Telegram. "batal" ends the change and keeps the draft; on a
card that still misses its kind it drops the draft, as there is nothing to go back to.
"""

import re
from typing import Final, Unpack

from ava.content.asset_tables import MAX_KIND_NAME_CHARS
from ava.holdings.kind_names import FIXED_KIND_NAMES
from ava.request.fields import MAX_HOLDING_DESCRIPTION_CHARS
from ava_client.holding_types import HoldingDraftChange
from bot.frozen import Frozen
from bot.holding_answers import SENSITIVE, unchanged_line
from bot.kind_lines import KIND_LINES
from bot.own_kinds import (
    MENDED_BY_ANOTHER_NAME,
    NOT_FITTING,
    kind_refusal_line,
    made_or_existing_kind,
)
from whatsapp import drafts
from whatsapp.asset_state import ChangeQuestion, KindChoice, OpenHolding
from whatsapp.choice_numbers import read_choice_number
from whatsapp.holding_drafts import AssetTurn, ask_kind, kind_choices, numbered, show_holding
from whatsapp.name_wait import without_formatting_marks
from whatsapp.words import Word

# "1" or "2", as numbered lists are typed ("1. saham"), then the kind or the description.
FIELD_PATTERN: Final = re.compile(r"([12])[.):]?(?:\s+(.*))?", re.DOTALL)
KIND_FIELD: Final = "1"
NAME_IS_FIXED: Final = "name_is_fixed"  # Yosan's refusal: one of its own kinds has the name


async def ask_change(turn: AssetTurn, open_holding: OpenHolding) -> list[str]:
    """ "ubah": what can change. A card waiting for a pick, an amount or its kind asks for
    that first."""
    if open_holding.holding_ids:
        return [open_holding.choices_text]
    if open_holding.amount is None:
        return [open_holding.card]
    if open_holding.is_missing_kind:
        return [await ask_kind(turn, open_holding.draft_id, open_holding.side)]
    kinds = await kind_choices(turn, open_holding.side)
    turn.ask(ChangeQuestion(open_holding.draft_id, kinds))
    ask = turn.own.change_ask.format(cancel=turn.voice.word(Word.CANCEL))
    return [f"{ask}\n\n{_kind_list(turn, kinds)}"]


def _kind_list(turn: AssetTurn, kinds: tuple[KindChoice, ...]) -> str:
    names = numbered([kind.label for kind in kinds])
    return f"{turn.own.kinds}\n{names}\n{turn.own.new_kind}"


def keep_unchanged(turn: AssetTurn, open_holding: OpenHolding) -> list[str]:
    """ "batal" during a change: the card as it was."""
    return [f"{turn.own.unchanged}\n{open_holding.card}\n\n{drafts.draft_words(turn.voice)}"]


async def reply_to_change(turn: AssetTurn, question: ChangeQuestion, text: str) -> list[str] | None:
    """The message after "ubah", or after "what kind is it?". None only for the second: a
    message that names no kind there is read as usual, so a new entry isn't lost."""
    text = text.strip()
    if question.is_kind_only:
        listed = _listed(question, text)
        if listed is not None:
            return await _pick(turn, question, listed)
        if (number := read_choice_number(text)) is not None:
            return _ask_again(turn, question, turn.own.off_list.format(number=number))
    field = FIELD_PATTERN.fullmatch(text)
    if field is None or not field[2]:
        if question.is_kind_only:
            return None
        cancel = turn.voice.word(Word.CANCEL)
        return _ask_again(turn, question, turn.own.change_not_read.format(cancel=cancel))
    if field[1] == KIND_FIELD:
        return await _change_kind(turn, question, field[2].strip())
    return await _describe(turn, question, field[2].strip())


def _ask_again(turn: AssetTurn, question: ChangeQuestion, said: str) -> list[str]:
    """What was wrong; the question stays open, timed from now."""
    turn.ask(question)
    return [said]


def _listed(question: ChangeQuestion, value: str) -> KindChoice | None:
    """The kind on the list with this number or name; Yosan's kinds in any language."""
    number = read_choice_number(value)
    if number is not None:
        return question.kinds[number - 1] if 1 <= number <= len(question.kinds) else None
    wanted = value.casefold()
    by_name = [kind for kind in question.kinds if kind.label.casefold() == wanted]
    if by_name:
        return by_name[0]
    fixed = {
        kind
        for names in FIXED_KIND_NAMES.values()
        for kind, name in names.items()
        if name.casefold() == wanted
    }
    return next((kind for kind in question.kinds if kind.kind in fixed), None)


async def _change_kind(turn: AssetTurn, question: ChangeQuestion, value: str) -> list[str]:
    listed = _listed(question, value)
    if listed is not None:
        return await _pick(turn, question, listed)
    if (number := read_choice_number(value)) is not None:
        return _ask_again(turn, question, turn.own.off_list.format(number=number))
    if len(value) > MAX_KIND_NAME_CHARS:
        return _ask_again(turn, question, KIND_LINES[turn.voice.language].bad_name)
    offered = ChangeQuestion(question.draft_id, question.kinds, question.is_kind_only, value)
    shown, yes = without_formatting_marks(value), turn.voice.word(Word.YES)
    return _ask_again(turn, offered, turn.own.offer_kind.format(name=shown, yes=yes))


async def _pick(turn: AssetTurn, question: ChangeQuestion, kind: KindChoice) -> list[str]:
    if kind.own_kind_id is not None:
        return await _changed(turn, question, custom_kind_id=kind.own_kind_id)
    return await _changed(turn, question, kind=str(kind.kind))


async def _describe(turn: AssetTurn, question: ChangeQuestion, text: str) -> list[str]:
    if len(text) > MAX_HOLDING_DESCRIPTION_CHARS:
        too_long = turn.lines.bad_description.format(limit=MAX_HOLDING_DESCRIPTION_CHARS)
        return _ask_again(turn, question, too_long)
    return await _changed(turn, question, description=text)


async def _changed(
    turn: AssetTurn, question: ChangeQuestion, **changes: Unpack[HoldingDraftChange]
) -> list[str]:
    """The changed card, or why not. A card number or a kind that doesn't fit asks again;
    anything else means the draft can't be changed any more, so it's forgotten."""
    changed = await turn.holdings.change(turn.user_id, question.draft_id, **changes)
    if "draft_id" in changed:
        return [await show_holding(turn, changed)]
    if changed.get("detail") == SENSITIVE:
        return _ask_again(turn, question, turn.voice.bot.sensitive)
    if changed.get("detail") in NOT_FITTING:
        return _ask_again(turn, question, KIND_LINES[turn.voice.language].not_fitting)
    turn.memory.holdings.pop(turn.user_id, None)
    return [unchanged_line(changed, turn.voice.chat)]


async def make_kind(turn: AssetTurn, question: ChangeQuestion, name: str, side: str) -> list[str]:
    """ "ya" to an offered kind: made, or the one that exists, and the draft takes it."""
    made = await made_or_existing_kind(
        turn.context.client, turn.memory.own_kinds, turn.user_id, name, side
    )
    if isinstance(made, str | Frozen):
        fixed_elsewhere = made == NAME_IS_FIXED  # this side's own fixed kinds are on the list
        said = kind_refusal_line(made, turn.voice.chat)
        if fixed_elsewhere or made in MENDED_BY_ANOTHER_NAME:
            again = ChangeQuestion(question.draft_id, question.kinds, question.is_kind_only)
            return _ask_again(turn, again, turn.own.not_this_side if fixed_elsewhere else said)
        return [said]
    kind_id, kind_name, said = made
    told = getattr(KIND_LINES[turn.voice.language], said).format(name=kind_name)
    return [told, *await _changed(turn, question, custom_kind_id=kind_id)]
