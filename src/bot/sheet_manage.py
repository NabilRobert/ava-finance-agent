"""The buttons on a connected or lost sheet on Telegram (A6a): 🔄 Perbarui sekarang, 🌐 Bahasa
sheet, Ganti sheet and Putuskan (each asked first), and 🔁 Coba lagi on a lost sheet. The
same as the web card's, through the same routes (src/ava/api/sheet_manage.py).
"""

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from ava import offered_languages
from ava_client.sheet import Sheet
from bot.approval import Tapped, approved_router
from bot.language import language_of
from bot.people import BotContext
from bot.replies import lines_for
from bot.sheet_answers import disconnect_reply, refresh_reply, retry_text
from bot.sheet_button_data import (
    DisconnectSheet,
    RefreshSheet,
    ReplaceSheet,
    RetrySheet,
    SheetLanguage,
    Step,
)
from bot.sheet_cards import confirm_buttons, language_buttons, lost_buttons
from bot.sheet_lines import SHEET_LANGUAGE_NAMES, sheet_lines_for
from bot.sheet_steps import start_steps

OK = 200


async def on_refresh(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    lines = sheet_lines_for(callback.from_user)
    frozen = lines_for(callback.from_user).frozen
    reply = await refresh_reply(Sheet(context.client), tapped.user_id, lines, frozen)
    await callback.answer(reply, show_alert=reply != lines.refreshing)


async def on_language(
    callback: CallbackQuery, context: BotContext, callback_data: SheetLanguage, tapped: Tapped
) -> None:
    """🌐 shows the languages offered; a pick sets the sheet's language, which only changes
    on purpose. An old button for one no longer offered (D154) shows the choice again."""
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    if not offered_languages.is_offered(callback_data.language):
        await tapped.shown.answer(lines.pick_language, reply_markup=language_buttons())
        return
    answer = await Sheet(context.client).set_language(tapped.user_id, callback_data.language)
    if answer["http_status"] != OK:
        await tapped.shown.edit_text(lines.gone)
        return
    name = SHEET_LANGUAGE_NAMES[callback_data.language]
    await tapped.shown.edit_text(lines.language_set.format(language=name))


async def on_replace(
    callback: CallbackQuery,
    state: FSMContext,
    callback_data: ReplaceSheet,
    tapped: Tapped,
) -> None:
    """Asked first; yes starts the walkthrough again. The current sheet is written until
    the new one passes."""
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    if callback_data.step == Step.ASK:
        buttons = confirm_buttons(lines.replace_yes, lines, ReplaceSheet)
        await tapped.shown.answer(lines.replace_question, reply_markup=buttons)
    elif callback_data.step == Step.YES:
        await tapped.shown.edit_reply_markup(reply_markup=None)
        await start_steps(tapped.shown, state, callback.from_user)
    else:
        await tapped.shown.edit_text(lines.cancelled)


async def on_disconnect(
    callback: CallbackQuery, context: BotContext, callback_data: DisconnectSheet, tapped: Tapped
) -> None:
    """Asked first; yes switches the sheet off, under the notice version the person is on."""
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    if callback_data.step == Step.ASK:
        buttons = confirm_buttons(lines.disconnect_yes, lines, DisconnectSheet)
        await tapped.shown.answer(lines.disconnect_question, reply_markup=buttons)
        return
    if callback_data.step == Step.NO:
        await tapped.shown.edit_text(lines.cancelled)
        return
    frozen = lines_for(callback.from_user).frozen
    reply = await disconnect_reply(Sheet(context.client), tapped.user_id, lines, frozen)
    await tapped.shown.edit_text(reply)


async def on_retry(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    """🔁 on a lost or paused sheet: one write now. Still refused, the lost message stays with
    its buttons; the answer says what's still wrong."""
    lines = sheet_lines_for(callback.from_user)
    frozen = lines_for(callback.from_user).frozen
    await callback.answer()
    answer = await Sheet(context.client).retry(tapped.user_id)
    text = retry_text(answer, lines, language_of(callback.from_user), frozen)
    if text in (lines.back, lines.gone):
        await tapped.shown.edit_text(text)
        return
    buttons = lost_buttons(lines) if answer.get("status") == "problem" else None
    await tapped.shown.answer(text, reply_markup=buttons)  # paused or frozen keeps its 🔁


def sheet_manage_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    approved = approved_router("approved sheet buttons")
    approved.callback_query(RefreshSheet.filter())(on_refresh)
    approved.callback_query(SheetLanguage.filter())(on_language)
    approved.callback_query(ReplaceSheet.filter())(on_replace)
    approved.callback_query(DisconnectSheet.filter())(on_disconnect)
    approved.callback_query(RetrySheet.filter())(on_retry)
    return approved
