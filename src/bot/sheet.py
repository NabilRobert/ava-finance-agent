"""The Google Sheet on Telegram (A6a, D62): `/sheet`, its notice and switch, and the link.

`/sheet` answers for where the person is (design, section 1):
- assets off: switch them on first;
- the sheet not agreed: its notice and switch;
- agreed, nothing connected: the four steps, then the link is waited for (bot/sheet_steps.py);
- connected: the link, the last update and its buttons (bot/sheet_manage.py);
- lost: what happened, with 🔁 Coba lagi.

Silent, like `/aset`, until assets open (BOT_ASSETS_OPEN).
"""

from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ava_client.sheet import Sheet
from bot.approval import Tapped, approved_router
from bot.asset_cards import notice_message
from bot.cell import sendable
from bot.language import language_of
from bot.people import BotContext
from bot.sheet_button_data import RecheckLink, SwitchSheet
from bot.sheet_cards import (
    connected_buttons,
    connected_message,
    lost_buttons,
    lost_text,
    switch_buttons,
)
from bot.sheet_lines import SheetLines, sheet_lines_for
from bot.sheet_manage import sheet_manage_router
from bot.sheet_steps import LINK, check_link, is_waiting_for_link, start_steps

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
        notice = await sheet.notice(language_of(message.from_user))
        buttons = switch_buttons(int(notice["version"]), lines)
        await message.answer(reply_markup=buttons, **sendable(notice_message(str(notice["text"]))))
    elif found["connection"] is None:
        await start_steps(message, context, state, user_id, lines)
    else:
        await _show_connection(message, found, lines)


async def _show_connection(message: Message, found: dict[str, Any], lines: SheetLines) -> None:
    sheet = found["connection"]
    if sheet["status"] == "lost":
        text = lost_text(sheet.get("lost_reason"), lines)
        await message.answer(text, reply_markup=lost_buttons(lines))
        return
    shown = connected_message(found, lines, language_of(message.from_user))
    buttons = connected_buttons(str(sheet["link"]), lines)
    await message.answer(reply_markup=buttons, **sendable(shown))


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
    await Sheet(context.client).switch(tapped.user_id, True, callback_data.notice_version)
    await tapped.shown.edit_reply_markup(reply_markup=None)
    await start_steps(tapped.shown, context, state, tapped.user_id, lines)


async def on_link(message: Message, context: BotContext, state: FSMContext, user_id: str) -> None:
    link = (message.text or "").strip()
    await check_link(message, context, state, user_id, (link, sheet_lines_for(message.from_user)))


async def on_recheck(
    callback: CallbackQuery, context: BotContext, state: FSMContext, tapped: Tapped
) -> None:
    """🔁 after a refusal: the person fixed it in Google, so the same link again."""
    await callback.answer()
    lines = sheet_lines_for(callback.from_user)
    link = (await state.get_data()).get(LINK)
    if not link:  # the wait ended (30 minutes, or connected): the link is asked for again
        await tapped.shown.answer(lines.step_link)
        return
    await check_link(tapped.shown, context, state, tapped.user_id, (str(link), lines))


def sheet_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router()
    approved = approved_router("approved sheet")
    approved.message(Command("sheet"))(on_sheet)
    approved.callback_query(SwitchSheet.filter())(on_switch)
    approved.callback_query(RecheckLink.filter())(on_recheck)
    # No state of its own (bot/sheet_steps.py): the wait is in the data, beside on_text.
    idle = StateFilter(None)
    approved.message(idle, F.text, ~F.text.startswith("/"), is_waiting_for_link)(on_link)
    router.include_router(approved)
    router.include_router(sheet_manage_router())
    return router
