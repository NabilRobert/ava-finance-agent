"""What the bot says, kept apart so changing a word touches no logic.

A person's lines come in their Telegram's language (D41): `lines_for` picks English,
Indonesian or Japanese from bot/lines_*.py, and the functions here build the buttons.
How a message is laid out (cards, bold, line breaks) is bot/layout.py. What the admin
is told stays English. The parser reads Indonesian money messages ("kopi 35rb")
whatever the language.
"""

import re
import uuid
from typing import Any

from aiogram.filters.callback_data import CallbackData
from aiogram.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, User

from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES
from bot.button_data import (
    DeleteAnswer,
    DropDraft,
    EditAmount,
    PickAmount,
    PickCategory,
    RenameDraft,
    SaveDraft,
    ShowCategories,
)
from bot.language import Language, language_of
from bot.lines import Lines
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA

CITATION = re.compile(r"\s*\[entry:[0-9a-fA-F-]{36}\]")
THINKING = "…"
LINES: dict[Language, Lines] = {"en": EN, "id": ID, "ja": JA}


def lines_for(who: User | None) -> Lines:
    """The lines in this person's Telegram language."""
    return LINES[language_of(who)]


def lines_in(language: str | None) -> Lines:
    """The lines for a language Ava stored, English for one it didn't or doesn't know."""
    for known, lines in LINES.items():
        if language == known:
            return lines
    return LINES["en"]


def bot_commands(lines: Lines) -> list[BotCommand]:
    return [BotCommand(command=name, description=text) for name, text in lines.commands]


def signin_link(web_url: str, token: str, lines: Lines) -> str:
    """After `#`, so the token never reaches a server log or a link preview (D30)."""
    return lines.signin_link.format(link=f"{web_url.rstrip('/')}/#signin={token}")


def newcomer_notice(
    display_name: str, username: str | None, telegram_user_id: int, user_id: str
) -> str:
    """What the admin is told about a newcomer: enough to recognise them (D23), no more.

    Arthur chose this on 2026-12-05. It stays in his Telegram chat after Yosan forgets the
    name, and it is never more: no IP or device, which Telegram doesn't give bots anyway.
    Sent as plain text (no parse mode), since the name is whatever the newcomer typed.
    """
    handle = f"@{username}" if username else "none"
    return (
        "Someone new is waiting for approval.\n"
        f"Name: {display_name}\n"
        f"Username: {handle}\n"
        f"Telegram id: {telegram_user_id}\n"
        f"Yosan user id: {user_id}\n"
        "Approve or decline in the admin console on Yosan's web app."
    )


MEMBER_NOTICE = "Someone asked to join a business. Check the admin console on Yosan's web app."
BUSINESS_NOTICE = "A new business is waiting for approval. Check the admin console on the web app."


def money(amount_minor: int, currency: str = "IDR") -> str:
    """Whole units as people write them: Rp35.000 for rupiah, ¥1,200 for yen (D39)."""
    if currency == "JPY":
        return f"¥{amount_minor:,}"
    return "Rp" + f"{amount_minor:,}".replace(",", ".")


def unreadable_line(why: str, lines: Lines) -> str:
    """Why a message has no draft, for the reasons a person can act on (D39)."""
    if why == "foreign_currency":
        return lines.foreign_currency
    if why == "unclear_currency":
        return lines.unclear_currency
    return lines.unreadable


def _button(text: str, data: CallbackData) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data.pack())


def draft_buttons(draft: dict[str, Any], lines: Lines) -> InlineKeyboardMarkup:
    draft_id = uuid.UUID(str(draft["draft_id"]))
    discard = _discard_button(draft_id, lines)
    if draft["amount_minor"] is None:
        choices = [
            _button(money(choice, draft["currency"]), PickAmount(draft_id=draft_id, amount=choice))
            for choice in draft["amount_choices"]
        ]
        return InlineKeyboardMarkup(inline_keyboard=[choices, [discard]])
    row = [
        _button(lines.save_button, SaveDraft(draft_id=draft_id)),
        _button(lines.amount_button, EditAmount(draft_id=draft_id, currency=draft["currency"])),
        _button(
            lines.category_button, ShowCategories(draft_id=draft_id, direction=draft["direction"])
        ),
    ]
    rename = _button(lines.name_button, RenameDraft(draft_id=draft_id))
    return InlineKeyboardMarkup(inline_keyboard=[row, [rename, discard]])


CATEGORIES_PER_ROW = 3


def category_buttons(draft_id: uuid.UUID, direction: str, lines: Lines) -> InlineKeyboardMarkup:
    """One button per category; a tap shows the draft in it again, for ✅, and Yosan
    remembers the choice once it's saved (D31).

    The categories keep Yosan's own Indonesian names in every language.
    """
    choices = INCOME_CATEGORIES if direction == "income" else SPENDING_CATEGORIES
    buttons = [
        _button(choice, PickCategory(draft_id=draft_id, category=choice)) for choice in choices
    ]
    rows = [
        buttons[start : start + CATEGORIES_PER_ROW]
        for start in range(0, len(buttons), CATEGORIES_PER_ROW)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[*rows, [_discard_button(draft_id, lines)]])


def _discard_button(draft_id: uuid.UUID, lines: Lines) -> InlineKeyboardButton:
    return _button(lines.discard_button, DropDraft(draft_id=draft_id))


def without_citations(answer: str) -> str:
    """The [entry:<id>] markers are for Yosan's grounding check, not for people."""
    return CITATION.sub("", answer).strip()


def delete_buttons(lines: Lines) -> InlineKeyboardMarkup:
    yes = InlineKeyboardButton(
        text=lines.delete_button, callback_data=DeleteAnswer(answer="yes").pack()
    )
    no = InlineKeyboardButton(
        text=lines.keep_button, callback_data=DeleteAnswer(answer="no").pack()
    )
    return InlineKeyboardMarkup(inline_keyboard=[[yes, no]])
