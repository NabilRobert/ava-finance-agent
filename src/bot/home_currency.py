"""A person's home currency in the bot (D39): asked once of a newcomer, after Accept.

Their answer decides how plain amounts ("kopi 500") are read in their own notes.
They can change it later on the web's Account page; past entries keep their
currency. A newcomer still waiting for approval may answer: it is their own
setting, and Ava's API lets any known person set it. The words are in Lines.
"""

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import replies
from bot.lines import Lines
from bot.people import BotContext

PREFIX = "home:"
CURRENCIES = ("IDR", "JPY")


def question_buttons(lines: Lines) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=lines.rupiah_button, callback_data=f"{PREFIX}IDR"),
        InlineKeyboardButton(text=lines.yen_button, callback_data=f"{PREFIX}JPY"),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


def chosen_line(currency: str, lines: Lines) -> str:
    if currency == "JPY":
        return lines.home_currency_chosen_yen
    return lines.home_currency_chosen_rupiah


async def ask_home_currency(message: Message, lines: Lines) -> None:
    await message.answer(lines.home_currency_question, reply_markup=question_buttons(lines))


async def on_home_currency(callback: CallbackQuery, context: BotContext) -> None:
    if callback.data is None or not isinstance(callback.message, Message):
        return
    currency = callback.data.removeprefix(PREFIX)
    if currency not in CURRENCIES:
        return  # not data this bot sent
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)  # stores nothing
    if person.user_id is None:
        await callback.answer()
        return
    await context.client.set_home_currency(person.user_id, currency)
    await callback.message.edit_text(chosen_line(currency, replies.lines_for(who)))
    await callback.answer()
