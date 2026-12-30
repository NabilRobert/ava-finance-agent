"""The Google Sheet on Telegram (A6a, D62): `/sheet`, its notice and switch, and the link.

`/sheet` answers for where the person is (design, section 1):
- assets off: switch them on first;
- the sheet not agreed: its notice and switch;
- agreed, nothing connected: the walkthrough, one step at a time, then the link is waited
  for (bot/sheet_walk.py, bot/sheet_steps.py);
- connected: the link, the last update, that the sheet is read-only, the web's Google
  Sheet page, and its buttons (bot/sheet_manage.py; 📒 Catatan in bot/sheet_entries.py);
- lost: what happened, with 🔁 Coba lagi.

Silent, like `/aset`, until assets open (BOT_ASSETS_OPEN).
"""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, User

from ava_client.sheet import Sheet, SheetConnectionResponse, SheetStateAnswer
from bot.approval import Tapped, approved_router
from bot.asset_cards import notice_message
from bot.cell import sendable
from bot.commands import TelegramCommand
from bot.frozen import on_telegram, read_frozen
from bot.language import language_of
from bot.people import BotContext
from bot.reports import IDLE_OR_REPORT_WAITING
from bot.sheet_button_data import RecheckLink, SwitchSheet, WalkTo
from bot.sheet_cards import (
    connected_buttons,
    connected_message,
    lost_buttons,
    lost_text,
    switch_buttons,
)
from bot.sheet_entries import sheet_entries_router
from bot.sheet_lines import SheetLines, sheet_lines_for
from bot.sheet_manage import sheet_manage_router
from bot.sheet_steps import LINK, check_link, is_waiting_for_link, show_step, start_steps
from bot.sheet_walk import WALK_STEPS

OK = 200
SERVICE_UNAVAILABLE = 503  # Yosan has no Google key: the sheet is off on this server


async def on_sheet(message: Message, context: BotContext, state: FSMContext, user_id: str) -> None:
    if not context.assets_open:
        return
    lines = sheet_lines_for(message.from_user)
    sheet = Sheet(context.client)
    found = await sheet.state(user_id)
    if found["http_status"] == SERVICE_UNAVAILABLE:
        await message.answer(lines.unavailable)
    elif not found["assets_on"]:
        await message.answer(lines.assets_first)
    elif not found["is_on"]:
        await _send_notice(message, sheet, message.from_user)
    elif found["connection"] is None:
        await start_steps(message, state, message.from_user)
    else:
        await _show_connection(message, found, found["connection"], lines, context.web_url)


async def _send_notice(reply_to: Message, sheet: Sheet, who: User | None) -> None:
    """The current notice with its switch: what agreeing agrees to."""
    notice = await sheet.notice(language_of(who))
    buttons = switch_buttons(int(notice["version"]), sheet_lines_for(who))
    await reply_to.answer(reply_markup=buttons, **sendable(notice_message(str(notice["text"]))))


async def _show_connection(
    message: Message,
    found: SheetStateAnswer,
    sheet: SheetConnectionResponse,
    lines: SheetLines,
    web_url: str,
) -> None:
    """The connected sheet (`sheet`, the connection in `found`), lost or not."""
    if sheet["status"] == "lost":
        text = lost_text(sheet.get("lost_reason"), lines)
        await message.answer(text, reply_markup=lost_buttons(lines))
        return
    language = language_of(message.from_user)
    text = connected_message(sheet, found["time_zone"], lines, language, web_url)
    is_paused = sheet["status"] == "paused"
    buttons = connected_buttons(str(sheet["link"]), lines, is_paused, bool(found["entries_on"]))
    await message.answer(reply_markup=buttons, **sendable(text))


async def on_switch(
    callback: CallbackQuery,
    context: BotContext,
    state: FSMContext,
    callback_data: SwitchSheet,
    tapped: Tapped,
) -> None:
    lines = sheet_lines_for(callback.from_user)
    await callback.answer()
    if not callback_data.is_on:
        await tapped.shown.edit_text(lines.not_now_reply)
        return
    sheet = Sheet(context.client)
    answer = await sheet.switch(tapped.user_id, True, callback_data.notice_version)
    await tapped.shown.edit_reply_markup(reply_markup=None)
    frozen = read_frozen(answer)
    if frozen is not None:  # the notice again would only be refused again (D102)
        await tapped.shown.answer(frozen.line(on_telegram(callback.from_user)))
        return
    if answer["http_status"] != OK:  # agreed to a notice that has changed since: the new one
        await _send_notice(tapped.shown, sheet, callback.from_user)
        return
    await start_steps(tapped.shown, state, callback.from_user)


async def on_link(message: Message, context: BotContext, state: FSMContext, user_id: str) -> None:
    link = (message.text or "").strip()
    await check_link(message, context, state, user_id, (link, message.from_user))


async def on_recheck(
    callback: CallbackQuery, context: BotContext, state: FSMContext, tapped: Tapped
) -> None:
    """🔁 after a refusal: the person fixed it in Google, so the same link again."""
    await callback.answer()
    who = callback.from_user
    link = (await state.get_data()).get(LINK)
    if not link:  # the wait ended (30 minutes, or connected): step 4 asks for it again
        await show_step(tapped.shown, context, state, tapped.user_id, (WALK_STEPS, who))
        return
    await check_link(tapped.shown, context, state, tapped.user_id, (str(link), who))


async def on_walk(
    callback: CallbackQuery,
    context: BotContext,
    state: FSMContext,
    callback_data: WalkTo,
    tapped: Tapped,
) -> None:
    """Mulai or ✅ Sudah: the next step of the walkthrough."""
    await callback.answer()
    if not 1 <= callback_data.step <= WALK_STEPS:
        return
    shown = (callback_data.step, callback.from_user)
    await show_step(tapped.shown, context, state, tapped.user_id, shown)


def sheet_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    approved = approved_router("approved sheet")
    approved.message(Command(TelegramCommand.SHEET))(on_sheet)
    approved.callback_query(SwitchSheet.filter())(on_switch)
    approved.callback_query(RecheckLink.filter())(on_recheck)
    approved.callback_query(WalkTo.filter())(on_walk)
    # No state of its own (bot/sheet_steps.py): the wait is in the data, beside on_text.
    approved.message(IDLE_OR_REPORT_WAITING, F.text, ~F.text.startswith("/"), is_waiting_for_link)(
        on_link
    )
    router.include_router(approved)
    router.include_router(sheet_manage_router())
    router.include_router(sheet_entries_router())
    return router
