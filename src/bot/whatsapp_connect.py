"""Connecting WhatsApp from Telegram (D71, W3): a button under /web's sign-in link.

The button shows while Yosan has a WhatsApp number and this person hasn't connected one.
A tap asks Ava for a code (6 digits, 5 minutes, one use) and answers with the wa.me link
that opens Yosan's chat with "HUBUNGKAN <code>" typed in, plus the code for typing it by
hand. Sending it and replying "YA" happens on WhatsApp (src/whatsapp/connecting.py).
"""

import logging

import httpx
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
)

from ava_client.whatsapp import WhatsApp
from bot import replies
from bot.approval import Tapped
from bot.lines import Lines
from bot.people import BotContext

OK = 200
log = logging.getLogger(__name__)


class ConnectWhatsApp(CallbackData, prefix="wa"):
    """The "Connect WhatsApp" button: who tapped it is all it needs."""


async def connect_button(
    context: BotContext, user_id: str, lines: Lines
) -> InlineKeyboardMarkup | None:
    """The button for /web's message, or None when it has nothing to offer. A failed look
    only hides the button: the sign-in link beside it matters more."""
    try:
        connection = await WhatsApp(context.client).connection(user_id)
    except httpx.HTTPError as error:
        log.warning("whatsapp_button_unavailable error_type=%s", type(error).__name__)
        return None
    if not connection["is_on"] or connection["connected_at"] is not None:
        return None
    button = InlineKeyboardButton(
        text=lines.connect_whatsapp_button, callback_data=ConnectWhatsApp().pack()
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


async def on_connect_whatsapp(callback: CallbackQuery, context: BotContext, tapped: Tapped) -> None:
    lines = replies.lines_for(callback.from_user)
    made = await WhatsApp(context.client).new_code(tapped.user_id)
    if made["http_status"] != OK:  # WhatsApp was switched off since /web
        await callback.answer(lines.whatsapp_off)
        return
    text = lines.whatsapp_code.format(code=made["code"], minutes=made["minutes"], link=made["link"])
    await tapped.shown.answer(
        text, parse_mode=None, link_preview_options=LinkPreviewOptions(is_disabled=True)
    )
    await callback.answer()
