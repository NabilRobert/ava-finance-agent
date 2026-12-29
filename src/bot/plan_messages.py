"""A plan in the Telegram chat (D140): "paket" says where it stands, and nothing is paid here.

Telegram's bot terms allow no payment for a digital service but their own Stars. So the bot
keeps no proof and takes no code. A code, or "sudah transfer" in words or under a photo, gets
one answer that points to the web's Paket page (bot/telegram_plan_lines.py).

- `on_code` runs before every other handler, so "PAKET 48213" is never taken as the name or
  the amount the bot was waiting for. When it isn't a code after all, the message goes on
  to the handler it would have reached.
- `is_about_a_payment` looks at every photo's caption first. Any other photo is what it is on
  any other day, and nobody is asked whether it is a proof.
"""

from typing import Final

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Message, User

from ava.parsing.payment_words import read_caption, read_payment_text
from ava.parsing.plan_questions import read_plan_message
from ava.parsing.plan_words import is_plan_word, may_hold_a_code, read_plan_code
from ava_client.payments import PlanRequestJson
from bot import plan_chat
from bot.approval import approved_router
from bot.language import language_of
from bot.people import BotContext
from bot.plan_answer_values import ChatWords
from bot.plan_answers import AnswerRules, answer_plan_message
from bot.plan_chat import PlanChat
from bot.plan_menu import reply_texts
from bot.reports import COMMAND as REPORT_COMMAND
from bot.telegram_plan_lines import (
    TELEGRAM_PLAN_LINES,
    WEB_COMMAND,
    approved_text,
    pay_elsewhere_text,
    rejected_text,
)
from bot.whatsapp_connect import read_connection

# How plan answers name the commands handlers.py registers for deleting and undoing it.
DELETE_COMMAND: Final = "/delete"
UNDO_COMMAND: Final = "/undo"


def _chat(context: BotContext, user_id: str, who: User | None) -> PlanChat:
    return PlanChat(context.client, user_id, language_of(who), WEB_COMMAND)


async def _pay_elsewhere(context: BotContext, chat: PlanChat) -> str:
    connection = await read_connection(context, chat.user_id)
    has_whatsapp = connection is not None and connection["connected_at"] is not None
    return pay_elsewhere_text(chat.language, has_whatsapp=has_whatsapp)


async def on_code(message: Message, context: BotContext, user_id: str) -> None:
    chat, text = _chat(context, user_id, message.from_user), message.text or ""
    is_worded = read_plan_code(text) is not None
    is_code = (
        await plan_chat.is_plans_on(chat)
        if is_worded
        else await plan_chat.own_bare_code(chat, text) is not None
    )
    if not is_code:
        raise SkipHandler  # an amount, or plans are off: the next handler reads it
    answer = await _pay_elsewhere(context, chat)
    if is_worded:
        answer = f"{answer}\n{TELEGRAM_PLAN_LINES[chat.language].meant_spending}"
    await message.answer(answer, parse_mode=None)


async def reply_about_plan(message: Message, context: BotContext, user_id: str, text: str) -> bool:
    """ "paket", "sudah transfer" or a plan question (D147), where it would have become a
    question. True if answered."""
    chat = _chat(context, user_id, message.from_user)
    if is_plan_word(text):
        return await _say(message, await plan_chat.plan_status(chat, _next_step))
    if read_payment_text(text) == "only" and await _answer_payment(message, context, chat):
        return True
    asked = read_plan_message(text)
    if asked is None:
        return False
    words = ChatWords(WEB_COMMAND, f"/{REPORT_COMMAND}", DELETE_COMMAND, UNDO_COMMAND)
    rules = AnswerRules(
        _next_step,
        "telegram",  # D140: Telegram names no price, amount or code
        words,
        pay_elsewhere=lambda: _pay_elsewhere(context, chat),
    )
    reply = await answer_plan_message(chat, asked, rules)
    return await _say(message, None if reply is None else reply_texts(reply))


async def _say(message: Message, answered: list[str] | None) -> bool:
    for each in answered or []:
        await message.answer(each, parse_mode=None)
    return answered is not None


async def is_about_a_payment(message: Message, context: BotContext, user_id: str) -> bool:
    """True when the photo's caption is payment words alone while a request is open: it is
    answered, and the photo is never fetched or kept."""
    if message.caption is None or read_caption(message.caption) != "only":
        return False
    return await _answer_payment(message, context, _chat(context, user_id, message.from_user))


async def _answer_payment(message: Message, context: BotContext, chat: PlanChat) -> bool:
    if await plan_chat.open_request(chat) is None:
        return False
    await message.answer(await _pay_elsewhere(context, chat), parse_mode=None)
    return True


def _next_step(chat: PlanChat, request: PlanRequestJson) -> list[str]:
    """What an open request waits for, with the way to the Paket page and no amount or code."""
    if request["state"] == "proof_sent":
        return [chat.lines.checking]
    if request["state"] == "rejected":
        return [rejected_text(chat.language)]
    if request["state"] == "approved":
        return [approved_text(chat.language, request["starts_by"], request["active_until"])]
    to_pay = TELEGRAM_PLAN_LINES[chat.language].to_pay
    return [to_pay.format(months=request["months"], web=WEB_COMMAND)]


async def plan_help(message: Message, context: BotContext, user_id: str) -> str | None:
    """/help's line about "paket"; None while plans are off."""
    chat = _chat(context, user_id, message.from_user)
    return chat.lines.help if await plan_chat.is_plans_on(chat) else None


def plan_router() -> Router:
    router = approved_router("approved plan messages")
    router.message(F.text.func(may_hold_a_code))(on_code)
    return router
