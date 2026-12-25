"""Connecting WhatsApp from Telegram (D71, W3): a button under /web's sign-in link, and a
line under /help and /web saying Yosan is on WhatsApp too.

The button shows while Yosan has a WhatsApp number and this person hasn't connected one.
A tap asks Ava for a code (6 digits, 5 minutes, one use) and answers with the wa.me link
that opens Yosan's chat with "HUBUNGKAN <code>" typed in, plus the code for typing it by
hand. Sending it and replying "YA" happens on WhatsApp (src/whatsapp/connecting.py).

The line carries Yosan's plain chat link, which Ava builds (ava/whatsapp/connect.py), so
nobody has to save the number. It only opens a chat the person starts (W1). Someone not
connected yet is told to connect first: a greeting from a WhatsApp no account knows would
start a new account there (D89), not reach this one.
"""

import asyncio
import logging
from typing import Final, Literal

import httpx
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
)

from ava_client.whatsapp import WhatsApp, WhatsAppConnectionJson
from bot import replies
from bot.approval import Tapped
from bot.lines import Lines
from bot.people import BotContext

OK = 200
# One indexed read in Ava answers in milliseconds; past this, /help goes without the line.
LOOKUP_TIMEOUT_SECONDS: Final = 2.0
log = logging.getLogger(__name__)

# Where the WhatsApp line is shown, which says how to connect from there.
type ShownIn = Literal["help", "web"]


class ConnectWhatsApp(CallbackData, prefix="wa"):
    """The "Connect WhatsApp" button: who tapped it is all it needs."""


async def read_connection(context: BotContext, user_id: str) -> WhatsAppConnectionJson | None:
    """This person's WhatsApp as Ava sees it; None when it can't be read in time. A failed or
    slow look only leaves WhatsApp out: the sign-in link or the help it sits beside matters
    more, and /help needed no call to Ava before the line was added.

    Read afresh each time, not cached, so someone who has just connected stops being told to
    connect first. A short timeout on this one call is enough to keep a slow Ava from holding
    up /help; the bot's client otherwise waits a minute, for streamed answers."""
    try:
        async with asyncio.timeout(LOOKUP_TIMEOUT_SECONDS):
            return await WhatsApp(context.client).connection(user_id)
    except (httpx.HTTPError, TimeoutError) as error:
        log.warning("whatsapp_connection_unavailable error_type=%s", type(error).__name__)
        return None


def whatsapp_too(
    connection: WhatsAppConnectionJson | None, lines: Lines, shown_in: ShownIn
) -> str | None:
    """The line saying Yosan is on WhatsApp too, with its chat link; None while it has no
    number, or when `connection` is None because it couldn't be read."""
    if connection is None or connection["chat_link"] is None:
        return None
    also = lines.whatsapp_too.format(link=connection["chat_link"])
    if connection["connected_at"] is not None:
        return also
    connect_first = (
        lines.whatsapp_connect_first_help
        if shown_in == "help"
        else lines.whatsapp_connect_first_web
    )
    return f"{also}\n{connect_first}"


def connect_button(
    connection: WhatsAppConnectionJson | None, lines: Lines
) -> InlineKeyboardMarkup | None:
    """The button for /web's message, or None when it has nothing to offer."""
    if connection is None or not connection["is_on"] or connection["connected_at"] is not None:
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
