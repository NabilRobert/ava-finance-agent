"""The first setup after approval, in Telegram (D43): language, home currency (D39), the daily
summary's time (D42) and the time zone, one message whose question changes with each tap.

Every answer is a button, so nobody has to type a value the bot might misread. The answers
so far ride in the buttons' data ("setup:ja|JPY|2100", button_data.SetupStep), so nothing is
kept in the bot between taps; the last tap sends them all to Ava at once. "Later" on any
step keeps what was answered so far and the defaults for the rest. The web asks the same
once if the setup is still open, and an approval on the web sends this first step at once
(web/routes_business.py).
"""

from typing import TYPE_CHECKING

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import replies
from bot.button_data import SetupStep
from bot.language import LANGUAGES, language_of, remember_chosen
from bot.lines import Lines

if TYPE_CHECKING:
    from bot.people import BotContext

LATER = "later"  # the first piece of a "Later" button's data, before the answers so far
SEPARATOR = "|"
STEP_COUNT = 4  # language, currency, summary time, time zone
LANGUAGE_NAMES = {"en": "English", "id": "Bahasa Indonesia", "ja": "日本語"}
CURRENCIES = ("IDR", "JPY")
# Common times for the summary; any other is set on the Account page. "off": no summary.
SUMMARY_TIMES = ("0001", "0700", "1200", "2100", "off")
TIME_ZONE_CODES = ("WIB", "WITA", "WIT", "JST")  # ava/people/setup.py: TIME_ZONES
BUTTONS_PER_ROW = 3

Button = tuple[str, str]  # (label, callback data)


def _keyboard(buttons: list[Button], choices: list[str], lines: Lines) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for start in range(0, len(buttons), BUTTONS_PER_ROW):
        row = buttons[start : start + BUTTONS_PER_ROW]
        rows.append([InlineKeyboardButton(text=label, callback_data=data) for label, data in row])
    later = SetupStep(answers=SEPARATOR.join([LATER, *choices])).pack()
    rows.append([InlineKeyboardButton(text=lines.setup_later_button, callback_data=later)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _time_label(code: str, lines: Lines) -> str:
    return lines.setup_off_button if code == "off" else f"{code[:2]}:{code[2:]}"


def step(choices: list[str], lines: Lines) -> tuple[str, InlineKeyboardMarkup]:
    """The question and buttons for the next step, given the answers so far."""

    def then(code: str) -> str:
        return SetupStep(answers=SEPARATOR.join([*choices, code])).pack()

    if len(choices) == 0:
        buttons = [(LANGUAGE_NAMES[code], then(code)) for code in LANGUAGES]
        return lines.setup_language_question, _keyboard(buttons, choices, lines)
    if len(choices) == 1:
        currency_labels = {"IDR": lines.rupiah_button, "JPY": lines.yen_button}
        buttons = [(currency_labels[code], then(code)) for code in CURRENCIES]
        return lines.home_currency_question, _keyboard(buttons, choices, lines)
    if len(choices) == 2:
        buttons = [(_time_label(code, lines), then(code)) for code in SUMMARY_TIMES]
        return lines.setup_time_question, _keyboard(buttons, choices, lines)
    buttons = [(code, then(code)) for code in TIME_ZONE_CODES]
    return lines.setup_zone_question, _keyboard(buttons, choices, lines)


def answers(choices: list[str]) -> dict[str, object]:
    """The answers so far as Ava's setup route takes them; a step not reached is left out."""
    body: dict[str, object] = {}
    keys = ("language", "home_currency", "summary", "time_zone")
    for key, choice in zip(keys, choices, strict=False):
        if key != "summary":
            body[key] = choice
        elif choice == "off":
            body["is_summary_enabled"] = False
        else:
            body.update(is_summary_enabled=True, summary_at=f"{choice[:2]}:{choice[2:]}")
    return body


def _is_valid(choices: list[str]) -> bool:
    """Only data this bot sent: each answer one of its step's choices."""
    allowed = (LANGUAGES, CURRENCIES, SUMMARY_TIMES, TIME_ZONE_CODES)
    if not 0 < len(choices) <= STEP_COUNT:
        return False
    return all(choice in options for choice, options in zip(choices, allowed, strict=False))


async def offer_setup(reply_to: Message, lines: Lines) -> None:
    text, buttons = step([], lines)
    await reply_to.answer(text, reply_markup=buttons)


async def on_setup(
    callback: CallbackQuery, context: "BotContext", callback_data: SetupStep
) -> None:
    if not isinstance(callback.message, Message):
        return
    who = callback.from_user
    person = await context.client.person(who.id, who.full_name, who.username)  # stores nothing
    if person.user_id is None:
        await callback.answer()
        return
    pieces = callback_data.answers.split(SEPARATOR)
    is_later = pieces[0] == LATER
    choices = pieces[1:] if is_later else pieces
    if choices and not _is_valid(choices):
        return  # not data this bot sent
    if choices:
        remember_chosen(who.id, choices[0])  # the next words are already in their language
    lines = replies.LINES[language_of(who)]
    if is_later or len(choices) == STEP_COUNT:
        await context.client.save_setup(person.user_id, answers(choices))
        await callback.message.edit_text(lines.setup_skipped if is_later else lines.setup_done)
    else:
        text, buttons = step(choices, lines)
        await callback.message.edit_text(text, reply_markup=buttons)
    await callback.answer()
