"""A person's home currency in the bot (D39): asked once of a newcomer, after Accept.

Their answer decides how plain amounts ("kopi 500") are read in their own notes.
They can change it later on the web's Account page; past entries keep their
currency. A newcomer still waiting for approval may answer: it is their own
setting, and Ava's API lets any known person set it.
"""

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.people import BotContext

PREFIX = "home:"
BUTTON_TEXT = {"IDR": "Rupiah (Rp)", "JPY": "Yen (¥)"}
QUESTION = (
    'Which currency do you spend in? Plain amounts such as "kopi 500" are read in it. '
    "You can change it later on the Account page."
)
CHOSEN = {
    "IDR": "Rupiah it is: plain amounts are read as rupiah. Write ¥ for yen.",
    "JPY": "Yen it is: plain amounts are read as yen. Write Rp for rupiah.",
}


def question_buttons() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=text, callback_data=f"{PREFIX}{currency}")
        for currency, text in BUTTON_TEXT.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


async def ask_home_currency(message: Message) -> None:
    await message.answer(QUESTION, reply_markup=question_buttons())


async def on_home_currency(callback: CallbackQuery, context: BotContext) -> None:
    if callback.data is None or not isinstance(callback.message, Message):
        return
    currency = callback.data.removeprefix(PREFIX)
    if currency not in CHOSEN:
        return  # not data this bot sent
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)  # stores nothing
    if person.user_id is None:
        await callback.answer()
        return
    await context.client.set_home_currency(person.user_id, currency)
    await callback.message.edit_text(CHOSEN[currency])
    await callback.answer()
