"""What the bot says, kept apart so changing a word touches no logic.

A person's lines come in their Telegram's language (D41): `lines_for` picks English,
Indonesian or Japanese from bot/lines_*.py, and the functions here fill in a line's
slots and build the buttons. What the admin is told stays English. The parser reads
Indonesian money messages ("kopi 35rb") whatever the language.
"""

import re
from typing import Any

from aiogram.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, User

from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES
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


def help_text(lines: Lines) -> str:
    """`/help`: what the bot does, then each command with its description."""
    commands = "\n".join(f"/{command} - {description}" for command, description in lines.commands)
    return f"{lines.help_intro}\n\n{commands}"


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


def draft_text(draft: dict[str, Any], lines: Lines) -> str:
    name = draft["transaction_name"]
    if draft["amount_minor"] is None:
        return lines.which_amount.format(name=name)
    kind = lines.income if draft["direction"] == "income" else lines.spent
    amount = money(draft["amount_minor"], draft["currency"])
    category, when = draft["category"], draft["occurred_on"]
    text = lines.draft.format(kind=kind, name=name, amount=amount, category=category, when=when)
    # "25rb" from someone whose home is yen: say it was read as rupiah (D39).
    return f"{text}\n{lines.implied_rupiah}" if draft.get("confirm_currency") else text


def unreadable_line(why: str, lines: Lines) -> str:
    """Why a message has no draft, for the reasons a person can act on (D39)."""
    if why == "foreign_currency":
        return lines.foreign_currency
    if why == "unclear_currency":
        return lines.unclear_currency
    return lines.unreadable


def draft_buttons(draft: dict[str, Any], lines: Lines) -> InlineKeyboardMarkup:
    draft_id = draft["draft_id"]
    discard = _discard_button(draft_id, lines)
    if draft["amount_minor"] is None:
        choices = [
            InlineKeyboardButton(
                text=money(choice, draft["currency"]), callback_data=f"pick:{draft_id}:{choice}"
            )
            for choice in draft["amount_choices"]
        ]
        return InlineKeyboardMarkup(inline_keyboard=[choices, [discard]])
    row = [
        InlineKeyboardButton(text=lines.save_button, callback_data=f"save:{draft_id}"),
        InlineKeyboardButton(
            text=lines.amount_button, callback_data=f"edit:{draft_id}:{draft['currency']}"
        ),
        InlineKeyboardButton(
            text=lines.category_button, callback_data=f"cats:{draft_id}:{draft['direction']}"
        ),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row, [discard]])


CATEGORIES_PER_ROW = 3


def category_buttons(draft_id: str, direction: str, lines: Lines) -> InlineKeyboardMarkup:
    """One button per category; a tap saves the draft in it, and Yosan remembers (D31).

    The categories keep Yosan's own Indonesian names in every language.
    """
    choices = INCOME_CATEGORIES if direction == "income" else SPENDING_CATEGORIES
    buttons = [
        InlineKeyboardButton(text=choice, callback_data=f"cat:{draft_id}:{choice}")
        for choice in choices
    ]
    rows = [
        buttons[start : start + CATEGORIES_PER_ROW]
        for start in range(0, len(buttons), CATEGORIES_PER_ROW)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[*rows, [_discard_button(draft_id, lines)]])


def _discard_button(draft_id: str, lines: Lines) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=lines.discard_button, callback_data=f"drop:{draft_id}")


def saved_text(entry: dict[str, Any], has_photo: bool, lines: Lines) -> str:
    line = lines.saved_with_photo if has_photo else lines.saved
    return line.format(
        name=entry["transaction_name"],
        amount=money(entry["amount_minor"], entry.get("currency", "IDR")),
    )


def gone_text(result: dict[str, Any], lines: Lines) -> str:
    """Why a draft's button did nothing: it was saved or turned down already, perhaps on the
    web (D37), or it's simply gone."""
    outcome, entry = result.get("outcome"), result.get("entry")
    if outcome == "saved" and entry is not None:
        saved: dict[str, Any] = entry
        amount = money(saved["amount_minor"], saved.get("currency", "IDR"))
        return lines.already_saved_as.format(name=saved["transaction_name"], amount=amount)
    if outcome == "saved":
        return lines.already_saved  # saved, and the entry deleted since
    if outcome == "discarded":
        return lines.already_discarded
    return lines.draft_gone


def without_citations(answer: str) -> str:
    """The [entry:<id>] markers are for Yosan's grounding check, not for people."""
    return CITATION.sub("", answer).strip()


def delete_buttons(lines: Lines) -> InlineKeyboardMarkup:
    yes = InlineKeyboardButton(text=lines.delete_button, callback_data="delete:yes")
    no = InlineKeyboardButton(text=lines.keep_button, callback_data="delete:no")
    return InlineKeyboardMarkup(inline_keyboard=[[yes, no]])


def deletion_pending(delete_after: str, lines: Lines) -> str:
    return lines.deletion_pending.format(day=delete_after[:10])
