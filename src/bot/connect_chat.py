"""Connect Telegram in the bot (D73, plan Q8): `/start connect_<token>` from the web page.

The bot claims the token for whoever opened it and asks "Connect this Telegram to
r***@gmail.com?" with Connect and Not me. Connect links the account, which is let in at
once (D78): the admin hears of the newcomer, with Block, and the first setup starts here.
Not me drops the token. A Telegram that already has its own account is told to sign in
with Telegram instead: there is no account merging in 2.2. A Telegram on the blocked list
(D91) hears nothing, as anyone blocked (D94).

The token is 32 characters, so the button's data ("connect:<token>:1") stays well under
Telegram's 64 bytes.
"""

from aiogram import Bot, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava_client.email import ChatClaimResponse, ChatConfirmResponse
from bot import replies
from bot.connect_lines import ConnectLines, connect_lines_for
from bot.decisions import block_button
from bot.people import BotContext
from bot.setup import offer_setup

CONNECT_PREFIX = "connect_"  # the page opens t.me/<bot>?start=connect_<token>
OK = 200
FORBIDDEN = 403  # the blocked list: say nothing
CONFLICT = 409


class ConnectChat(CallbackData, prefix="connect"):
    token: str
    approve: bool


def _buttons(token: str, lines: ConnectLines) -> InlineKeyboardMarkup:
    keys = [
        InlineKeyboardButton(text=text, callback_data=ConnectChat(token=token, approve=yes).pack())
        for text, yes in ((lines.connect, True), (lines.cancel, False))
    ]
    return InlineKeyboardMarkup(inline_keyboard=[keys])


def _refusal(status_code: int, lines: ConnectLines) -> str:
    return lines.has_account if status_code == CONFLICT else lines.gone


async def ask_to_connect(message: Message, context: BotContext, token: str) -> None:
    """The link was opened: claim it for this Telegram and ask, showing whose email it is."""
    if message.from_user is None:
        return
    lines = connect_lines_for(message.from_user)
    body = {"token": token, "telegram_user_id": message.from_user.id}
    answer = await context.client.call("POST", "/v1/chat-connect/claim", body=body)
    if answer.status_code == FORBIDDEN:
        return
    if answer.status_code != OK:
        await message.answer(_refusal(answer.status_code, lines))
        return
    claimed: ChatClaimResponse = answer.json()
    question = lines.question.format(email=claimed["masked_email"])
    await message.answer(question, parse_mode=None, reply_markup=_buttons(token, lines))


async def _tell_admin(bot: Bot, context: BotContext, who: User, user_id: str) -> None:
    if context.admin_telegram_id is None:
        return
    notice = replies.newcomer_notice(who.full_name, who.username, who.id, user_id)
    await bot.send_message(
        context.admin_telegram_id, notice, parse_mode=None, reply_markup=block_button(user_id)
    )


async def on_connect(
    callback: CallbackQuery, bot: Bot, context: BotContext, callback_data: ConnectChat
) -> None:
    who = callback.from_user
    lines = connect_lines_for(who)
    body = {
        "token": callback_data.token,
        "telegram_user_id": who.id,
        "approve": callback_data.approve,
        "display_name": who.full_name,
        "username": who.username,
    }
    answer = await context.client.call("POST", "/v1/chat-connect/confirm", body=body)
    if answer.status_code == FORBIDDEN:
        await callback.answer()  # stops the button's spinner; nothing is said
        return
    confirmed: ChatConfirmResponse | None = answer.json() if answer.status_code == OK else None
    connected = confirmed if confirmed is not None and confirmed["status"] == "connected" else None
    text = lines.connected if connected is not None else lines.declined
    if answer.status_code != OK:
        text = _refusal(answer.status_code, lines)
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    await callback.message.edit_reply_markup(reply_markup=None)  # one answer per question
    await callback.message.answer(text)
    if connected is not None:
        await _tell_admin(bot, context, who, connected["user_id"])
        await offer_setup(callback.message, replies.lines_for(who))


def connect_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    router = Router(name="connect_chat")
    router.callback_query(ConnectChat.filter())(on_connect)
    return router
