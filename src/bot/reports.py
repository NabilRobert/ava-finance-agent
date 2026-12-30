"""/lapor on Telegram (D98): a report or an idea in three steps, then a fixed "thanks".

1. /lapor, or "lapor" without the slash (D158), asks which: 🐞 Problem or 💡 Idea.
2. The tap waits for the text, as the other typed waits do (bot/typed_waits.py): tapping
   any other button ends the wait. Past the limit it's asked for again.
3. The text is shown back with ✅ Send and ✖️ Cancel. Send asks Yosan to keep it; a card
   or account number is refused there, by the same check entries use.

As on WhatsApp, "batal" typed at the text or Send step drops the report. Any other text
while it waits for Send is answered as usual and the report keeps waiting, so its Send still
sends it (bot/handlers.py, IDLE_OR_REPORT_WAITING). Before, that text got no reply at all
(bug 135). The Send step isn't one of the typed waits: those end at any button tap, Send's
own included. Starting another typed wait (renaming a draft, say) replaces it, and its Send
then says it's gone.

Only an approved person who accepted the agreement gets here (bot/approval.py), and the
router exists only while REPORTS_ON is on (bot/app.py). The admin's fixed replies reach
the person through the web back end's notice, as entry fixes do (web/routes/report_inbox.py).
"""

from typing import Final, Literal

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava.content.report_tables import MAX_REPORT_CHARS
from ava.parsing.typed_words import is_cancel_word, normal_word
from ava.reports.vocabulary import REPORTS_PER_DAY
from ava_client.reports import ReportKindName, ReportOutcome, send_report
from bot import replies
from bot.approval import Tapped, approved_router
from bot.commands import TelegramCommand
from bot.language import language_of
from bot.people import BotContext
from bot.report_lines import ReportLines, report_lines_for
from bot.support_lines import SUPPORT_LINES, with_support
from bot.typo_lines import SPELLINGS

COMMAND: Final = TelegramCommand.REPORT


class Reporting(StatesGroup):
    text = State()  # waiting for the report's text
    confirm = State()  # the text is shown back, waiting for Send or Cancel


# Where everyday typed text is read: no wait, or a report waiting for Send, which an answer
# doesn't end (bug 135). A typed text wait (Reporting.text and the others) reads it instead.
IDLE_OR_REPORT_WAITING: Final = StateFilter(None, Reporting.confirm)


class PickReportKind(CallbackData, prefix="rpk"):
    kind: Literal["bug", "idea"]


class SendReport(CallbackData, prefix="rps"):
    """Carries nothing: the text waits in the chat's state."""


class DropReport(CallbackData, prefix="rpd"):
    """Carries nothing, like SendReport."""


def _kind_buttons(lines: ReportLines) -> InlineKeyboardMarkup:
    bug = InlineKeyboardButton(text=lines.bug, callback_data=PickReportKind(kind="bug").pack())
    idea = InlineKeyboardButton(text=lines.idea, callback_data=PickReportKind(kind="idea").pack())
    return InlineKeyboardMarkup(inline_keyboard=[[bug, idea]])


def _confirm_buttons(lines: ReportLines) -> InlineKeyboardMarkup:
    send = InlineKeyboardButton(text=lines.send, callback_data=SendReport().pack())
    drop = InlineKeyboardButton(text=lines.cancel, callback_data=DropReport().pack())
    return InlineKeyboardMarkup(inline_keyboard=[[send, drop]])


def is_report_word(text: str) -> bool:
    """ "lapor" or "report" alone, without the slash: opens a report too, as on WhatsApp (D158)."""
    return normal_word(text) in SPELLINGS["report"]


async def on_lapor(message: Message, state: FSMContext) -> None:
    """/lapor, or "lapor": which kind? Any earlier unsent report is dropped."""
    await state.clear()
    lines = report_lines_for(message.from_user)
    await message.answer(lines.ask_kind, reply_markup=_kind_buttons(lines))


async def on_kind(
    callback: CallbackQuery, state: FSMContext, callback_data: PickReportKind, tapped: Tapped
) -> None:
    """🐞 or 💡: the next message is the text."""
    lines = report_lines_for(callback.from_user)
    await state.set_state(Reporting.text)
    await state.set_data({"kind": callback_data.kind})
    ask = lines.ask_bug if callback_data.kind == "bug" else lines.ask_idea
    await tapped.shown.edit_reply_markup(reply_markup=None)
    await tapped.shown.answer(ask.format(limit=MAX_REPORT_CHARS))
    await callback.answer()


async def on_cancel_word(message: Message, state: FSMContext) -> None:
    """ "batal" typed instead of the text or of ✖️ Cancel: nothing is kept."""
    await state.clear()
    await message.answer(report_lines_for(message.from_user).cancelled)


async def on_text(message: Message, state: FSMContext) -> None:
    """The text: shown back with Send and Cancel, or asked for again past the limit."""
    lines = report_lines_for(message.from_user)
    text = (message.text or "").strip()
    if not text or len(text) > MAX_REPORT_CHARS:
        await message.answer(lines.too_long.format(limit=MAX_REPORT_CHARS))
        return  # still waiting
    await state.set_state(Reporting.confirm)
    await state.update_data(text=text)
    await message.answer(lines.confirm.format(text=text), reply_markup=_confirm_buttons(lines))


def _outcome_line(
    outcome: ReportOutcome, lines: ReportLines, who: User, support_email: str | None
) -> str:
    if outcome == "sent":
        return with_support(lines.sent, SUPPORT_LINES[language_of(who)].report, support_email)
    if outcome == "sensitive_number":
        return replies.lines_for(who).sensitive
    if outcome == "daily_limit":
        return lines.daily_limit.format(limit=REPORTS_PER_DAY)
    return lines.gone  # switched off meanwhile, or turned away by the gates


async def _waiting_report(state: FSMContext) -> tuple[ReportKindName, str] | None:
    """The kind and text waiting for Send; None if nothing waits (sent, dropped, or a
    restart forgot it)."""
    if await state.get_state() != Reporting.confirm.state:
        return None
    waiting = await state.get_data()
    kind, text = waiting.get("kind"), waiting.get("text")
    if kind not in ("bug", "idea") or not isinstance(text, str):
        return None
    return ("bug" if kind == "bug" else "idea"), text


async def on_send(
    callback: CallbackQuery, state: FSMContext, context: BotContext, tapped: Tapped
) -> None:
    lines = report_lines_for(callback.from_user)
    waiting = await _waiting_report(state)
    await state.clear()
    await tapped.shown.edit_reply_markup(reply_markup=None)
    await callback.answer()
    if waiting is None:
        await tapped.shown.answer(lines.gone)
        return
    kind, text = waiting
    outcome = await send_report(context.client, tapped.user_id, kind, text, "telegram")
    line = _outcome_line(outcome, lines, callback.from_user, context.support_email)
    await tapped.shown.answer(line)


async def on_drop(callback: CallbackQuery, state: FSMContext, tapped: Tapped) -> None:
    await state.clear()
    await tapped.shown.edit_reply_markup(reply_markup=None)
    await callback.answer()
    await tapped.shown.answer(report_lines_for(callback.from_user).cancelled)


def reports_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = approved_router("reports")
    router.message(Command(COMMAND))(on_lapor)
    router.callback_query(PickReportKind.filter())(on_kind)
    writing = StateFilter(Reporting.text, Reporting.confirm)
    router.message(writing, F.text.func(is_cancel_word))(on_cancel_word)
    router.message(StateFilter(Reporting.text), F.text, ~F.text.startswith("/"))(on_text)
    router.message(F.text.func(is_report_word))(on_lapor)  # after on_text: there it's the text
    router.callback_query(SendReport.filter())(on_send)
    router.callback_query(DropReport.filter())(on_drop)
    return router
