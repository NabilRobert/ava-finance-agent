"""The Catatan and Per bulan tabs' switch on Telegram (sheet 2.1, section 2), as on the web's
sheet card (web/src/components/sheet/SheetEntriesSwitch.vue), through the same route
(src/ava/api_sheet_entries.py).

📒 on a connected sheet's /sheet message names what a tap does. Switching on shows the tabs'
own notice first and agrees to the version shown (D49); Nanti saja changes nothing.
Switching off happens at once, and what's written stays in the sheet; the /sheet message
it was tapped on then offers 📒 on again. Switching on is tapped on the notice, a message of
its own, so the /sheet message above keeps its old button until /sheet is asked again.
"""

from aiogram import Router
from aiogram.types import CallbackQuery

from ava_client.sheet import Sheet
from bot.approval import Tapped, approved_router
from bot.asset_cards import notice_message
from bot.cell import sendable
from bot.language import language_of
from bot.people import BotContext
from bot.sheet_button_data import EntriesOff, EntriesOn, Step
from bot.sheet_cards import connected_buttons, entries_notice_buttons
from bot.sheet_lines import SheetLines, sheet_lines_for

OK = 200


async def _send_notice(tapped: Tapped, sheet: Sheet, lines: SheetLines, language: str) -> None:
    notice = await sheet.entries_notice(language)
    buttons = entries_notice_buttons(int(notice["version"]), lines)
    await tapped.shown.answer(reply_markup=buttons, **sendable(notice_message(str(notice["text"]))))


async def on_entries_on(
    callback: CallbackQuery, context: BotContext, callback_data: EntriesOn, tapped: Tapped
) -> None:
    """📒 shows the notice; Nyalakan agrees to that version. A version changed meanwhile
    shows the current notice instead, and a sheet disconnected meanwhile says so."""
    lines = sheet_lines_for(callback.from_user)
    sheet = Sheet(context.client)
    await callback.answer()
    if callback_data.step == Step.ASK:
        await _send_notice(tapped, sheet, lines, language_of(callback.from_user))
        return
    if callback_data.step == Step.NO:
        await tapped.shown.edit_text(lines.entries_not_now_reply)
        return
    answer = await sheet.switch_entries(tapped.user_id, True, callback_data.notice_version)
    await tapped.shown.edit_reply_markup(reply_markup=None)
    if answer["http_status"] == OK:
        await tapped.shown.answer(lines.entries_on)
    elif (await sheet.state(tapped.user_id)).get("connection") is None:
        await tapped.shown.answer(lines.gone)
    else:
        await _send_notice(tapped, sheet, lines, language_of(callback.from_user))


async def on_entries_off(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    """Off at once. Already off (an old 📒 tapped again) writes no second stopped line."""
    lines = sheet_lines_for(callback.from_user)
    sheet = Sheet(context.client)
    found = await sheet.state(tapped.user_id)
    connection = found.get("connection")
    if connection is None:
        await callback.answer(lines.gone, show_alert=True)
        return
    if found["entries_on"]:
        await sheet.switch_entries(tapped.user_id, False, int(found["entries_notice_version"]))
    await callback.answer(lines.entries_off)
    is_paused = connection["status"] == "paused"
    buttons = connected_buttons(str(connection["link"]), lines, is_paused, False)
    await tapped.shown.edit_reply_markup(reply_markup=buttons)


def sheet_entries_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    approved = approved_router("approved sheet entries")
    approved.callback_query(EntriesOn.filter())(on_entries_on)
    approved.callback_query(EntriesOff.filter())(on_entries_off)
    return approved
