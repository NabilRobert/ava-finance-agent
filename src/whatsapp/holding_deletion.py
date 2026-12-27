"""Switching assets off on WhatsApp, and deleting the holdings (D57, D119), typed instead of
tapped. The rules, the 3 days and most of the words are Telegram's (bot/holding_deletion.py).

"aset mati" asks: 1 keeps the holdings and switches off, 2 goes on to deleting them:

1. the explanation, with the person's own numbers and "download a copy first";
2. after "ya", the warning, and typing HAPUS, DELETE or 削除;
3. the date it happens. Assets are off from here, and "urungkan" keeps the holdings
   (whatsapp/commands.py).

"batal" changes nothing at any step, and nothing is deleted before the typed word.
"""

from bot.holding_deletion import explanation
from bot.holding_deletion_lines import DELETION_LINES, DeletionLines, is_deletion_word
from bot.layout import day_label
from whatsapp.asset_state import OffStep, SwitchOffQuestion
from whatsapp.choice_numbers import read_choice_number
from whatsapp.holding_drafts import AssetTurn, numbered
from whatsapp.words import LARGEST_CHOICE_NUMBER, Word

KEEP, DELETE = 1, 2  # the numbers of "keep your holdings, or delete them?"


def _lines(turn: AssetTurn) -> DeletionLines:
    return DELETION_LINES[turn.voice.language]


async def ask_switch_off(turn: AssetTurn) -> list[str]:
    """ "aset mati": keep the holdings, or delete them?"""
    if not await turn.holdings.is_on(turn.user_id):
        return [turn.lines.assets_off]
    return _ask_keep_or_delete(turn)


async def answer_switch_off(
    turn: AssetTurn, question: SwitchOffQuestion, word: Word | None
) -> list[str] | None:
    """The reply to this step's answer; None for any other message, read as usual."""
    if word is Word.CANCEL:
        return [turn.own.still_on]
    if question.step is OffStep.KEEP_OR_DELETE:
        return await _keep_or_delete(turn, word)
    if question.step is OffStep.EXPLAINED:
        return _warn(turn) if word is Word.YES else None
    return None if word is not None else await _check_typed_word(turn)


def _ask_keep_or_delete(turn: AssetTurn) -> list[str]:
    turn.ask(SwitchOffQuestion(OffStep.KEEP_OR_DELETE))
    lines = _lines(turn)
    choices = numbered([lines.keep_button, lines.delete_button])
    leave = turn.own.leave_on.format(cancel=turn.voice.word(Word.CANCEL))
    return [f"{lines.keep_or_delete}\n{choices}\n\n{leave}"]


async def _keep_or_delete(turn: AssetTurn, word: Word | None) -> list[str] | None:
    number = None if word is not None else read_choice_number((turn.message.text or "").strip())
    if number is None or number > LARGEST_CHOICE_NUMBER:
        return None
    if number == KEEP:
        await turn.holdings.switch_off(turn.user_id)
        return [_lines(turn).switched_off]
    if number == DELETE:
        return await _explain(turn)
    return _ask_keep_or_delete(turn)


async def _explain(turn: AssetTurn) -> list[str]:
    deletion = await turn.holdings.deletion(turn.user_id)
    if not deletion["count"]:
        await turn.holdings.switch_off(turn.user_id)
        return [_lines(turn).nothing_to_delete]
    turn.ask(SwitchOffQuestion(OffStep.EXPLAINED))
    voice = turn.voice
    go_on = turn.own.go_on.format(yes=voice.word(Word.YES), cancel=voice.word(Word.CANCEL))
    return [f"{explanation(deletion, _lines(turn), voice.bot)}\n\n{go_on}"]


def _warn(turn: AssetTurn) -> list[str]:
    turn.ask(SwitchOffQuestion(OffStep.TYPE_WORD))
    lines = _lines(turn)
    return [f"{lines.warning}\n\n{lines.type_word.format(word=lines.word)}"]


async def _check_typed_word(turn: AssetTurn) -> list[str]:
    """The exact word asks for the deletion; anything else deletes nothing."""
    lines = _lines(turn)
    if not is_deletion_word(turn.message.text or "", lines):
        return [lines.wrong_word.format(word=lines.word)]
    asked = await turn.holdings.ask_deletion(turn.user_id)
    when = day_label(str(asked["delete_on"]), turn.voice.bot)
    return [turn.own.will_delete.format(date=when, undo=turn.voice.word(Word.UNDO))]
