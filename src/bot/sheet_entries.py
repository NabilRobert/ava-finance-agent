"""The Catatan and Per bulan tabs' switch on Telegram (sheet 2.1, section 2), as on the web's
sheet card (web/src/components/sheet/SheetEntriesSwitch.vue), through the same route
(src/ava/api/sheet_entries.py).

📒 on a connected sheet's /sheet message names what a tap does. Switching on shows the tabs'
own notice first and agrees to the version shown (D49); Nanti saja changes nothing.
Switching off happens at once, and what's written stays in the sheet; the /sheet message
it was tapped on then offers 📒 on again. Switching on is tapped on the notice, a message of
its own, so the /sheet message above keeps its old button until /sheet is asked again.
"""

from aiogram import Router
from aiogram.types import CallbackQuery, User

from ava_client.sheet import Sheet, SheetStateAnswer, SheetSwitchAnswer
from bot.approval import Tapped, approved_router
from bot.asset_cards import notice_message
from bot.cell import sendable
from bot.frozen import on_telegram, read_frozen
from bot.language import language_of
from bot.people import BotContext
from bot.replies import lines_for
from bot.sheet_button_data import EntriesOff, EntriesOn, Step
from bot.sheet_cards import connected_buttons, entries_notice_buttons
from bot.sheet_lines import SheetLines, sheet_lines_for

OK = 200
RATE_LIMITED = "rate_limited"  # too many switches this hour (api/sheet_entries.py)


async def _send_notice(tapped: Tapped, sheet: Sheet, lines: SheetLines, language: str) -> None:
    notice = await sheet.entries_notice(language)
    buttons = entries_notice_buttons(int(notice["version"]), lines)
    await tapped.shown.answer(reply_markup=buttons, **sendable(notice_message(str(notice["text"]))))


def _why_refused(found: SheetStateAnswer, lines: SheetLines) -> str | None:
    """What stands in the switch's way, from a fresh read of the sheet: the sheet off on this
    server, assets off, or no sheet connected. None when nothing does."""
    if found["http_status"] != OK:
        return lines.unavailable
    if not found["assets_on"]:
        return lines.assets_first
    if not found["is_on"] or found["connection"] is None:
        return lines.gone
    return None


async def _refusal(
    answer: SheetSwitchAnswer, sheet: Sheet, tapped: Tapped, lines: SheetLines, who: User
) -> str | None:
    """Why a switch was refused: too many switches this hour, the account frozen (D102), or
    what `_why_refused` finds."""
    if answer.get("reason") == RATE_LIMITED:
        return lines_for(who).slow_down
    frozen = read_frozen(answer)
    if frozen is not None:  # else the notice would show again, and be refused again
        return frozen.line(on_telegram(who))
    return _why_refused(await sheet.state(tapped.user_id), lines)


async def on_entries_on(
    callback: CallbackQuery, context: BotContext, callback_data: EntriesOn, tapped: Tapped
) -> None:
    """📒 shows the notice; Nyalakan agrees to that version. Refused, it says why; with
    nothing else in the way, the notice changed meanwhile, so the current one shows."""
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
        return
    reason = await _refusal(answer, sheet, tapped, lines, callback.from_user)
    if reason is not None:
        await tapped.shown.answer(reason)
    else:
        await _send_notice(tapped, sheet, lines, language_of(callback.from_user))


async def on_entries_off(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    """Off at once. Already off (an old 📒 tapped again), Yosan changes nothing. Refused, it
    says why and the button stays as it was."""
    lines = sheet_lines_for(callback.from_user)
    sheet = Sheet(context.client)
    found = await sheet.state(tapped.user_id)
    reason = _why_refused(found, lines)
    if reason is None:
        version = int(found["entries_notice_version"])
        answer = await sheet.switch_entries(tapped.user_id, False, version)
        if answer["http_status"] != OK:
            reason = await _refusal(answer, sheet, tapped, lines, callback.from_user)
            reason = reason or lines.entries_unchanged
    if reason is not None:
        await callback.answer(reason, show_alert=True)
        return
    await callback.answer(lines.entries_off)
    connection = found["connection"]
    assert connection is not None  # _why_refused found none in the way, so it's connected
    is_paused = connection["status"] == "paused"
    buttons = connected_buttons(str(connection["link"]), lines, is_paused, False)
    await tapped.shown.edit_reply_markup(reply_markup=buttons)


def sheet_entries_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    approved = approved_router("approved sheet entries")
    approved.callback_query(EntriesOn.filter())(on_entries_on)
    approved.callback_query(EntriesOff.filter())(on_entries_off)
    return approved
