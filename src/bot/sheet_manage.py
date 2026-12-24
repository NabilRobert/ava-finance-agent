"""The buttons on a connected or lost sheet on Telegram (A6a): 🔄 Perbarui sekarang, 🌐 Bahasa
sheet, Ganti sheet and Putuskan (each asked first), and 🔁 Coba lagi on a lost sheet. The
same as the web card's, through the same routes (src/ava/api/sheet_manage.py).
"""

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from ava_client.sheet import Sheet
from bot.approval import Tapped, approved_router
from bot.frozen import is_frozen
from bot.people import BotContext
from bot.replies import lines_for
from bot.sheet_button_data import (
    DisconnectSheet,
    RefreshSheet,
    ReplaceSheet,
    RetrySheet,
    SheetLanguage,
    Step,
)
from bot.sheet_cards import confirm_buttons, language_buttons, lost_buttons, lost_text
from bot.sheet_lines import SHEET_LANGUAGE_NAMES, sheet_lines_for
from bot.sheet_steps import start_steps
from bot.sheet_walk_lines import walk_lines_for

OK = 200
TOO_MANY_REQUESTS = 429


async def on_refresh(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    lines = sheet_lines_for(callback.from_user)
    sheet = Sheet(context.client)
    answer = await sheet.refresh(tapped.user_id)
    if answer["http_status"] == OK:
        reply = lines.refreshing
    elif answer["http_status"] == TOO_MANY_REQUESTS:
        reply = lines.refreshed_recently
    elif is_frozen(answer):
        reply = lines_for(callback.from_user).frozen
    elif await _is_paused(sheet, tapped.user_id):  # a 🔄 from before it was paused
        reply = lines.paused
    else:
        reply = lines.gone
    await callback.answer(reply, show_alert=answer["http_status"] != OK)


async def _is_paused(sheet: Sheet, user_id: str) -> bool:
    connection = (await sheet.state(user_id)).get("connection")
    return connection is not None and connection.get("status") == "paused"


async def on_language(
    callback: CallbackQuery, context: BotContext, callback_data: SheetLanguage, tapped: Tapped
) -> None:
    """🌐 shows the three; a pick sets the sheet's language, which only changes on purpose."""
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    if not callback_data.language:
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
    sheet = Sheet(context.client)
    found = await sheet.state(tapped.user_id)
    answer = await sheet.switch(tapped.user_id, False, int(found.get("notice_version", 1)))
    if answer["http_status"] == OK:
        await tapped.shown.edit_text(lines.disconnected)
    elif is_frozen(answer):
        await tapped.shown.edit_text(lines_for(callback.from_user).frozen)
    else:  # still connected: saying "disconnected" would be untrue
        await tapped.shown.edit_text(lines.gone)


async def on_retry(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    """🔁 on a lost or paused sheet: one write now. Still refused, the lost message stays with
    its buttons; the answer says what's still wrong."""
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    answer = await Sheet(context.client).retry(tapped.user_id)
    status = answer.get("status")
    if status == "connected":
        await tapped.shown.edit_text(lines.back)
    elif status == "paused":
        await tapped.shown.answer(lines.still_paused)
    elif answer.get("problem") == "google_busy":
        busy = walk_lines_for(callback.from_user).refused["google_busy"]
        await tapped.shown.answer(busy, reply_markup=lost_buttons(lines))
    elif status == "problem":
        reason = "forbidden" if answer.get("problem") == "viewer_only" else "not_found"
        await tapped.shown.answer(lost_text(reason, lines), reply_markup=lost_buttons(lines))
    elif is_frozen(answer):  # the lost message keeps its 🔁 for after the Freeze
        await tapped.shown.answer(lines_for(callback.from_user).frozen)
    else:
        await tapped.shown.edit_text(lines.gone)


def sheet_manage_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    approved = approved_router("approved sheet buttons")
    approved.callback_query(RefreshSheet.filter())(on_refresh)
    approved.callback_query(SheetLanguage.filter())(on_language)
    approved.callback_query(ReplaceSheet.filter())(on_replace)
    approved.callback_query(DisconnectSheet.filter())(on_disconnect)
    approved.callback_query(RetrySheet.filter())(on_retry)
    return approved
