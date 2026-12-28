"""A Yosan username in the Telegram chat (D144): "username citra" or "/username citra" sets
it, the word alone says it, and the question's button uses the suggestion.

The router runs right after the plan's, before any wait for a name or an amount, so
"username citra" is never taken as an asset's name. Only this word sets one: recording
never stops for the question.
"""

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from ava.parsing.username_words import read_username_word
from bot.approval import Tapped, approved_router
from bot.button_data import UseUsername
from bot.language import Language, language_of
from bot.people import BotContext
from bot.replies import lines_for
from bot.username_chat import UsernameAnswer, UsernameChat, button_reply, username_reply
from bot.username_lines import USERNAME_LINES


def _is_username_word(text: str | None) -> bool:
    return text is not None and read_username_word(text) is not None


def use_button(suggestion: str, language: Language) -> InlineKeyboardMarkup:
    label = USERNAME_LINES[language].use_button.format(suggestion=suggestion)
    data = UseUsername(name=suggestion).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, callback_data=data)]]
    )


def _offer(answer: UsernameAnswer, language: Language) -> InlineKeyboardMarkup | None:
    return None if answer.offered is None else use_button(answer.offered, language)


async def on_username(message: Message, context: BotContext, user_id: str) -> None:
    who = message.from_user
    language = language_of(who)
    chat = UsernameChat(context.client, user_id, language, lines_for(who).frozen)
    answer = await username_reply(chat, read_username_word(message.text or "") or "")
    await message.answer(answer.text, parse_mode=None, reply_markup=_offer(answer, language))


async def on_use(
    callback: CallbackQuery, context: BotContext, callback_data: UseUsername, tapped: Tapped
) -> None:
    await callback.answer()
    who = callback.from_user
    language = language_of(who)
    chat = UsernameChat(context.client, tapped.user_id, language, lines_for(who).frozen)
    answer = await button_reply(chat, callback_data.name)
    try:  # the question stays readable; only its button goes, so it isn't tapped twice
        await tapped.shown.edit_reply_markup(reply_markup=None)
    except TelegramAPIError:
        pass  # too old to edit, or already without it: the answer below still comes
    await tapped.shown.answer(answer.text, parse_mode=None, reply_markup=_offer(answer, language))


def usernames_router() -> Router:
    router = approved_router("approved username messages")
    router.message(F.text.func(_is_username_word))(on_username)
    router.callback_query(UseUsername.filter())(on_use)
    return router
