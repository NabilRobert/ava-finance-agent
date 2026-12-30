"""A plan in the Telegram chat (D140): "paket" says where it stands, and nothing is paid here.

Telegram's bot terms allow no payment for a digital service but their own Stars. So the bot
keeps no proof and takes no code. A code, or "sudah transfer" in words or under a photo, gets
one answer that points to the web's Paket page (bot/telegram_plan_lines.py).

- `on_code` runs before every other handler, so "PAKET 48213" is never taken as the name or
  the amount the bot was waiting for. When it isn't a code after all, the message goes on
  to the handler it would have reached.
- `is_about_a_payment` looks at every photo's caption first. Any other photo is what it is on
  any other day, and nobody is asked whether it is a proof.
- A plan question gets its approved answer (D147); the menu comes as buttons. The message
  right after one may pick, follow up or thank (bot/plan_follow_ups.py).
"""

import time
from typing import Final

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava.parsing.payment_words import read_caption, read_payment_text
from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_message
from ava.parsing.plan_words import is_plan_word, may_hold_a_code, read_plan_code
from ava_client.payments import PlanRequestJson
from bot import plan_chat
from bot.approval import Tapped, approved_router
from bot.button_data import PickPlanTopic
from bot.language import language_of
from bot.people import BotContext
from bot.plan_answer_values import ChatWords
from bot.plan_answers import AnswerRules, PlanReply, answer_plan_message, texts_for
from bot.plan_chat import PlanChat
from bot.plan_follow_ups import (
    AfterPlan,
    answer_after_plan,
    counts_of,
    read_after_plan,
    remember_plan_reply,
    send_counts,
)
from bot.plan_standing import is_opened
from bot.plan_texts import MenuTexts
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
    reply = await answer_plan_message(chat, asked, _rules(context, chat))
    if reply is None:
        return False
    remember_plan_reply(context.plan_answers, user_id, asked, time.monotonic())
    await _send(message, reply)
    await send_counts(chat.payments, counts_of(asked, "answered"))
    return True


async def reply_after_plan(message: Message, context: BotContext, user_id: str) -> bool:
    """A pick, a follow-up or thanks right after a plan answer (D147). Every message ends
    that answer's turn. True if answered."""
    last = context.plan_answers.take(user_id, time.monotonic())
    if last is None:
        return False
    chat = _chat(context, user_id, message.from_user)
    after = read_after_plan(last, message.text or "", texts_for(chat.language).menu)
    return after is not None and await _answer_after(message, context, chat, after)


async def on_menu_pick(
    callback: CallbackQuery, context: BotContext, callback_data: PickPlanTopic, tapped: Tapped
) -> None:
    chat = _chat(context, tapped.user_id, callback.from_user)
    picked = AfterPlan(PlanQuestion(callback_data.topic, None), is_picked=True)
    await _answer_after(tapped.shown, context, chat, picked)
    await callback.answer()


async def _answer_after(
    message: Message, context: BotContext, chat: PlanChat, after: AfterPlan
) -> bool:
    rules, memory = _rules(context, chat), context.plan_answers
    answered = await answer_after_plan(chat, after, rules, memory, time.monotonic())
    if answered is None:
        return False
    await _send(message, answered.reply)
    await send_counts(chat.payments, answered.counts)
    return True


def _rules(context: BotContext, chat: PlanChat) -> AnswerRules:
    words = ChatWords(WEB_COMMAND, f"/{REPORT_COMMAND}", DELETE_COMMAND, UNDO_COMMAND)
    return AnswerRules(
        _next_step,
        "telegram",  # D140: Telegram names no price, amount or code
        words,
        pay_elsewhere=lambda: _pay_elsewhere(context, chat),
    )


async def _send(message: Message, reply: PlanReply) -> None:
    """The lines, then the menu: its intro and outro over one button per topic."""
    for line in reply.lines:
        await message.answer(line, parse_mode=None)
    if reply.menu is not None:
        text = f"{reply.menu.intro}\n{reply.menu.outro}"
        await message.answer(text, parse_mode=None, reply_markup=_menu_buttons(reply.menu))


def _menu_buttons(menu: MenuTexts) -> InlineKeyboardMarkup:
    rows = list[list[InlineKeyboardButton]]()
    for item in menu.items:
        picked = PickPlanTopic(topic=PlanTopic(item.topic)).pack()
        rows.append([InlineKeyboardButton(text=item.label, callback_data=picked)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def end_plan_turn(context: BotContext, user_id: str) -> None:
    """A photo ends a plan answer's turn, as any message does (R22)."""
    context.plan_answers.take(user_id, time.monotonic())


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
    request = await plan_chat.open_request(chat)
    if request is None:
        return False
    if request["state"] == "approved" and await is_opened(chat.payments, chat.user_id):
        # Paid, and the account is open: nothing is left to do on the web (D160).
        days = request["first_day"], request["active_until"]
        await message.answer(plan_chat.opened_text(chat.language, *days), parse_mode=None)
        return True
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
    router.callback_query(PickPlanTopic.filter())(on_menu_pick)
    return router
