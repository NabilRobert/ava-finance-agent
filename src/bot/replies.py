"""What the bot says, kept apart so changing a word touches no logic.

A person's lines come in their Telegram's language (D41): `lines_for` picks English,
Indonesian or Japanese from bot/lines_*.py, and the functions here build the buttons.
How a message is laid out (cards, bold, line breaks) is bot/layout.py. What the admin
is told stays English. The parser reads Indonesian money messages ("kopi 35rb")
whatever the language.
"""

import re
import uuid
from collections.abc import Mapping
from datetime import datetime

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    BotCommand,
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    User,
)

from ava.deletion.owners import BLOCK_GRACE
from ava.parsing.amount import Currency
from ava_client.signin import SigninLink
from bot.button_data import (
    DeleteAnswer,
    DropDraft,
    EditAmount,
    PickAmount,
    RenameDraft,
    SaveDraft,
    ShowCategories,
)
from bot.card_entry import card_entry_of
from bot.language import Language, language_of
from bot.lines import Lines
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA

CITATION = re.compile(r"\s*\[(?:entry|holding):[0-9a-fA-F-]{36}\]")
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


def signin_link(web_url: str, link: SigninLink, lines: Lines) -> str:
    """The token after `#`, so it never reaches a server log or a link preview (D30); the
    code as plain text under it, which the page asks for once the link is open."""
    address = f"{web_url.rstrip('/')}/#signin={link.token}"
    return lines.signin_link.format(link=address, code=link.code)


def copy_code_button(code: str, lines: Lines) -> InlineKeyboardMarkup:
    """One tap copies the code (Telegram's CopyTextButton), so it can be pasted on the page."""
    button = InlineKeyboardButton(text=lines.copy_code, copy_text=CopyTextButton(text=code))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def newcomer_notice(
    display_name: str, username: str | None, telegram_user_id: int, user_id: str
) -> str:
    """What the admin is told about a newcomer: enough to recognise them (D23), no more.

    Chosen on 2026-12-05. It stays in the admin's Telegram chat after Yosan forgets the
    name, and it is never more: no IP or device, which Telegram doesn't give bots anyway.
    Sent as plain text (no parse mode), since the name is whatever the newcomer typed.
    Personal use is open (D78), so it is information, with Block for abuse.
    """
    handle = f"@{username}" if username else "none"
    return (
        "Someone new joined Yosan.\n"
        f"Name: {display_name}\n"
        f"Username: {handle}\n"
        f"Telegram id: {telegram_user_id}\n"
        f"Yosan user id: {user_id}\n"
        "Block them below only for abuse: the account shuts, its web sessions end, and its data "
        f"is deleted {BLOCK_GRACE.days} days later unless you unblock it."
    )


def business_notice(name: str) -> str:
    """A new business waits for the admin (D79). Plain text: the name is the maker's."""
    return f"A new business is waiting for approval: {name}"


def newcomers_today(count: int) -> str:
    return f"New today: {count}"


# The admin's buttons and answers (bot/decisions.py), in English like the notices above.
BLOCK_BUTTON = "🚫 Block"
APPROVE_BUTTON = "✅ Approve"
DECLINE_BUTTON = "❌ Decline"
ADMIN_ONLY = "Only the admin can do that (and the bot needs AVA_ADMIN_KEY)."
OWN_ACCOUNT = "That's your own account: Block doesn't work on it."


def blocked(delete_after: datetime) -> str:
    """The Block's answer, with when the data goes unless the admin unblocks it (D91)."""
    return (
        "Blocked: the account is shut and its web sessions ended. Its data is deleted after "
        f"{delete_after:%Y-%m-%d %H:%M} UTC unless you unblock it on the admin page."
    )


def code_report_notice(paused_until: datetime) -> str:
    """Someone reported a sign-in code they didn't ask for (D97). Yosan keeps only a keyed
    hash of the address, so the notice can't say which one, and it shouldn't anyway."""
    return (
        "Someone reported a sign-in code email they didn't ask for. Codes to that address "
        f"are paused until {paused_until:%Y-%m-%d %H:%M} UTC. Several reports close together "
        "may mean someone is trying people's addresses."
    )


ALREADY_BLOCKED = "Already blocked, or no such person."
ALREADY_DECIDED = "That was already decided."
BUSINESS_APPROVED = "Business approved."
BUSINESS_DECLINED = "Business declined."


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


def draft_buttons(draft: Mapping[str, object], lines: Lines) -> InlineKeyboardMarkup:
    draft_id = uuid.UUID(str(draft["draft_id"]))
    entry = card_entry_of(draft)
    discard = _discard_button(draft_id, lines)
    if entry.amount_minor is None:
        choices = [
            _button(money(choice, entry.currency), PickAmount(draft_id=draft_id, amount=choice))
            for choice in entry.amount_choices
        ]
        return InlineKeyboardMarkup(inline_keyboard=[choices, [discard]])
    currency = Currency(entry.currency)
    direction = str(draft["direction"])  # a shown draft always has one; it picks the categories
    row = [
        _button(lines.save_button, SaveDraft(draft_id=draft_id)),
        _button(lines.amount_button, EditAmount(draft_id=draft_id, currency=currency)),
        _button(lines.category_button, ShowCategories(draft_id=draft_id, direction=direction)),
    ]
    rename = _button(lines.name_button, RenameDraft(draft_id=draft_id))
    return InlineKeyboardMarkup(inline_keyboard=[row, [rename, discard]])


def _discard_button(draft_id: uuid.UUID, lines: Lines) -> InlineKeyboardButton:
    return _button(lines.discard_button, DropDraft(draft_id=draft_id))


def without_citations(answer: str) -> str:
    """The [entry:<id>] and [holding:<id>] markers are for Yosan's grounding check, not
    for people."""
    return CITATION.sub("", answer).strip()


def delete_buttons(lines: Lines) -> InlineKeyboardMarkup:
    yes = InlineKeyboardButton(
        text=lines.delete_button, callback_data=DeleteAnswer(answer="yes").pack()
    )
    no = InlineKeyboardButton(
        text=lines.keep_button, callback_data=DeleteAnswer(answer="no").pack()
    )
    return InlineKeyboardMarkup(inline_keyboard=[[yes, no]])
