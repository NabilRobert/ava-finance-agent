"""Assets on WhatsApp (D51, D119): the "aset" word, its switch, and the answers to what
Yosan asked about a holding. The holding's own steps are in holding_drafts.py and
holding_changes.py; the words, cards, total and routes are Telegram's (bot/assets.py).

- "aset" shows the notice while assets are off, and "ya" within 10 minutes switches them on
  under that version of it, then goes on with the holding that led there. With them on, it
  shows the total. It follows BOT_ASSETS_OPEN, as /aset does: closed, it is read as help.
- "sheet" and its words are the Google Sheet's (sheet.py, D120).
- "aset mati" switches them off, keeping the holdings or deleting them (holding_deletion.py).
- An open question is answered by a number, a word or a text; any other message closes it
  and is read as usual. It is forgotten only once its answer worked, so a retry still works.
"""

from dataclasses import dataclass, replace

from bot.asset_cards import notice_message, worth_message
from whatsapp import holding_changes, holding_deletion, holding_drafts, sheet
from whatsapp.asset_state import (
    AssetQuestion,
    ChangeQuestion,
    DisconnectSheetQuestion,
    OpenHolding,
    SpendOrHoldQuestion,
    SwitchOffQuestion,
    SwitchOnQuestion,
)
from whatsapp.choice_numbers import read_choice_number
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage
from whatsapp.holding_drafts import AssetTurn
from whatsapp.words import LARGEST_CHOICE_NUMBER, Typed, Word

SPENDING, HOLDING = 1, 2  # the numbers of "spending, or something you own?"


@dataclass(frozen=True)
class AsSpending:
    """The person said "spending": this message, read as an entry."""

    message: IncomingMessage


type AssetReply = list[str] | AsSpending | None


async def reply_about_assets(turn: AssetTurn, typed: Typed | None) -> AssetReply:
    """The reply to an answer, a word or a number about assets; None for any other message."""
    word = None if typed is None else typed.word
    asked = turn.memory.question_of(turn.user_id, turn.context.state.clock())
    if asked is not None:
        # A photo answers nothing, yet it moves on from the question like any other message:
        # the next "ya" is about the photo's card (bug 151).
        has_answer = not turn.message.has_media
        answered = await _answer(turn, asked.question, word) if has_answer else None
        turn.memory.close(turn.user_id, asked)
        if answered is not None:
            return answered
    if turn.context.is_assets_open:
        shown = await _answer_command(turn, word)
        if shown is not None:
            return shown
    open_holding = turn.memory.holdings.get(turn.user_id)
    if open_holding is None or turn.message.has_media:
        return None
    return await _about_open_holding(turn, open_holding, word)


async def _answer_command(turn: AssetTurn, word: Word | None) -> list[str] | None:
    """The words that work only while assets are open, the Google Sheet's among them."""
    if word is Word.ASSETS:
        return await _show_assets(turn)
    if word is Word.ASSETS_OFF:
        return await holding_deletion.ask_switch_off(turn)
    return await sheet.answer_sheet_word(turn, word)


async def _about_open_holding(
    turn: AssetTurn, open_holding: OpenHolding, word: Word | None
) -> list[str] | None:
    """A draft word, or the number of the holding an update is for."""
    if word is Word.YES:
        return await holding_drafts.save_holding(turn, open_holding)
    if word is Word.CANCEL:
        return await holding_drafts.drop_holding(turn, open_holding)
    if word is Word.EDIT:
        return await holding_changes.ask_change(turn, open_holding)
    number = read_choice_number((turn.message.text or "").strip())
    if number is None or not open_holding.holding_ids:
        return None
    return await holding_drafts.pick_holding(turn, open_holding, number)


async def _answer(turn: AssetTurn, question: AssetQuestion, word: Word | None) -> AssetReply:
    if isinstance(question, SwitchOnQuestion):
        return await _answer_switch_on(turn, question, word)
    if isinstance(question, SpendOrHoldQuestion):
        return await _answer_spend_or_hold(turn, question, word)
    if isinstance(question, SwitchOffQuestion):
        return await holding_deletion.answer_switch_off(turn, question, word)
    if isinstance(question, DisconnectSheetQuestion):
        return await sheet.answer_disconnect(turn, word)
    return await _answer_change(turn, question, word)


async def _answer_switch_on(
    turn: AssetTurn, question: SwitchOnQuestion, word: Word | None
) -> list[str] | None:
    if word is Word.CANCEL:
        if question.holding_text is None:
            return [turn.lines.not_now_reply]
        lines = turn.lines
        return [lines.nothing_saved.format(spending=lines.spending_button)]
    if word is not Word.YES:
        return None
    switched = await turn.holdings.switch(turn.user_id, True, question.notice_version)
    if "is_on" not in switched:
        # A newer notice since is shown first: nobody switches on under one they didn't see.
        return await _show_notice(turn, question.holding_text)
    if question.holding_text is None:
        return [turn.lines.switched_on]
    return [turn.lines.switched_on, *await _hold(turn, question.holding_text)]


async def _answer_spend_or_hold(
    turn: AssetTurn, question: SpendOrHoldQuestion, word: Word | None
) -> AssetReply:
    if word is Word.CANCEL:
        return [turn.lines.dropped]
    number = None if word is not None else read_choice_number((turn.message.text or "").strip())
    if number == SPENDING:
        return AsSpending(replace(turn.message, text=question.text))
    if number == HOLDING:
        return await _hold(turn, question.text)
    if number is not None and number <= LARGEST_CHOICE_NUMBER:
        turn.ask(question)
        return [holding_drafts.spend_or_hold_text(turn)]
    return None


async def _hold(turn: AssetTurn, text: str) -> list[str]:
    """The text as a holding; with assets off, the notice first, and the text waits for it."""
    drafted = await holding_drafts.draft_holding(turn, f"aset {text}")  # always one (D55)
    if drafted is not None:
        return drafted
    return (
        await _show_notice(turn, text) if turn.context.is_assets_open else [turn.lines.assets_off]
    )


async def _answer_change(
    turn: AssetTurn, question: ChangeQuestion, word: Word | None
) -> list[str] | None:
    """ "ya" makes an offered kind; "batal" leaves the card as it was. With no kind offered,
    "ya" saves the card, and so does "batal" drop one that never had a kind."""
    if word is None:
        return await holding_changes.reply_to_change(turn, question, turn.message.text or "")
    open_holding = turn.memory.holdings[turn.user_id]  # question_of checked it is this draft
    if word is Word.YES and question.offered_kind is not None:
        name, side = question.offered_kind, open_holding.side
        return await holding_changes.make_kind(turn, question, name, side)
    if word is Word.CANCEL and not open_holding.is_missing_kind:
        return holding_changes.keep_unchanged(turn, open_holding)
    return None


async def _show_assets(turn: AssetTurn) -> list[str]:
    """The total, or with assets off the notice and how to switch on."""
    voice = turn.voice
    if await turn.holdings.is_on(turn.user_id):
        worth = as_whatsapp(worth_message(await turn.holdings.worth(turn.user_id), turn.lines))
        hint = turn.own.switch_off_hint.format(off=voice.word(Word.ASSETS_OFF))
        return [f"{worth}\n\n{hint}"]
    return await _show_notice(turn)


async def _show_notice(turn: AssetTurn, holding_text: str | None = None) -> list[str]:
    """The notice and how to switch on; `holding_text` is the holding to go on with then."""
    voice = turn.voice
    notice = await turn.holdings.notice(voice.language)
    turn.ask(SwitchOnQuestion(notice["version"], holding_text))
    ask = turn.own.switch_on_ask.format(yes=voice.word(Word.YES), cancel=voice.word(Word.CANCEL))
    return [f"{as_whatsapp(notice_message(notice['text']))}\n\n{ask}"]
