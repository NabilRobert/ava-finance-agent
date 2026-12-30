"""The kind line before every other step (D156): a typed message whose words call for it is
taken here, ahead of a plan's code or menu, a username, a wait for an amount, a name or a
date, the assets steps and the holding offer, so "rumah berantakan, aku mau bunuh diri"
never gets a holding's "write it again with the amount".

It goes on as any message does once those steps are skipped: a holding with its amount or an
entry is still offered, with the line first (assets.py: offer_holding, handlers.py:
entry_from_text); anything else reaches Ask, which gives the line. Whatever waited goes on
waiting: this message answers none of it. This router is the dispatcher's first (app.py).
"""

from aiogram import F, Router
from aiogram.types import Message

from ava.ask.kind_line import kind_line_for
from bot.approval import approved_router
from bot.assets import offer_holding
from bot.handlers import entry_from_text
from bot.people import BotContext


def has_kind_line(text: str) -> bool:
    return kind_line_for(text) is not None


async def on_kind_line_text(message: Message, context: BotContext, user_id: str) -> None:
    assert message.text is not None  # the filter read it
    if await offer_holding(message, context, user_id, message.text):
        return  # a holding with its amount, the line first (bot/holding_answers.py)
    await entry_from_text(message, context, user_id, message.text)


def kind_line_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only. No state
    filter, so it is read in every state; commands ("/help") go on to their handlers."""
    approved = approved_router("kind line first")
    approved.message(F.text.func(has_kind_line), ~F.text.startswith("/"))(on_kind_line_text)
    return approved
