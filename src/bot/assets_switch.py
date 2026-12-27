"""Switching assets on from Telegram (D51, D119): the notice, its buttons, and `/aset`.

The notice comes from `/aset`, or from "something I own" said about a message sent while
assets were off. That message waits in BotContext.waiting_texts under a short token, which
"Switch on" carries (SwitchForHolding), so bot/assets.py can go on with it.
"""

import uuid
from typing import Final

from aiogram.types import CallbackQuery, Message

from ava_client.holdings import Holdings
from bot.approval import Tapped
from bot.asset_button_data import SwitchAssets
from bot.asset_cards import notice_message, switch_buttons, worth_message
from bot.asset_lines import asset_lines_for
from bot.cell import SendArguments, sendable
from bot.holding_deletion import switch_off_buttons
from bot.holding_deletion_lines import deletion_lines_for
from bot.language import Language, language_of
from bot.people import BotContext, keep_newest

MAX_WAITING: Final = 200  # messages kept for a question's answer; the oldest go first


def keep_waiting(context: BotContext, text: str) -> str:
    """Keeps a message until its question is answered; the token its buttons carry."""
    token = uuid.uuid4().hex[:12]
    keep_newest(context.waiting_texts, token, text, MAX_WAITING)
    return token


async def on_aset(message: Message, context: BotContext, user_id: str) -> None:
    """Silent, like an unknown command, until assets open (BOT_ASSETS_OPEN)."""
    if not context.assets_open:
        return
    holdings = Holdings(context.client)
    if not await holdings.is_on(user_id):
        await show_notice(message, context)
        return
    worth = worth_message(await holdings.worth(user_id), asset_lines_for(message.from_user))
    off = switch_off_buttons(deletion_lines_for(message.from_user))
    await message.answer(reply_markup=off, **sendable(worth))


async def show_notice(message: Message, context: BotContext, token: str | None = None) -> None:
    """The notice and its switch; `token` is the message to go on with, None for no message."""
    text, version = await _notice(context, language_of(message.from_user))
    buttons = switch_buttons(version, asset_lines_for(message.from_user), token)
    await message.answer(reply_markup=buttons, **text)


async def _notice(context: BotContext, language: Language) -> tuple[SendArguments, int]:
    notice = await Holdings(context.client).notice(language)
    return sendable(notice_message(str(notice["text"]))), int(notice["version"])


async def on_switch(
    callback: CallbackQuery, context: BotContext, callback_data: SwitchAssets, tapped: Tapped
) -> None:
    await callback.answer()
    if callback_data.is_on:
        await switch_on(callback, context, callback_data.notice_version, tapped)
        return
    await tapped.shown.edit_text(asset_lines_for(callback.from_user).not_now_reply)


async def switch_on(
    callback: CallbackQuery,
    context: BotContext,
    notice_version: int,
    tapped: Tapped,
    token: str | None = None,
) -> bool:
    """Whether assets are on now, said where the notice stood. A notice that changed since
    is shown again, as nobody switches on under one they weren't shown."""
    switched = await Holdings(context.client).switch(tapped.user_id, True, notice_version)
    lines = asset_lines_for(callback.from_user)
    if "is_on" in switched:
        await tapped.shown.edit_text(lines.switched_on)
        return True
    text, version = await _notice(context, language_of(callback.from_user))
    await tapped.shown.edit_text(reply_markup=switch_buttons(version, lines, token), **text)
    return False
