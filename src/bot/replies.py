"""What the bot says, kept apart so changing a word touches no logic.

English for now; the parser reads Indonesian money messages ("kopi 35rb").
"""

import re
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES

CITATION = re.compile(r"\s*\[entry:[0-9a-fA-F-]{36}\]")

WELCOME = (
    "Hi, I'm Yosan. Write what you spent the way you'd tell a friend (\"kopi 35rb\"), "
    "send a receipt photo with a caption, or ask me about your money. "
    "Send /web to use Yosan in your browser. "
    "Please don't send PINs, passwords or card numbers."
)
# People not yet let in get these fixed lines and nothing else: no call to the model, and
# after a few messages not even these (newcomer_limit.py).
WAITING = "Thanks! You're not verified yet. Please contact the owner to get verified."
STILL_WAITING = "You're not verified yet. Please contact the owner to get verified."
# The commands Telegram suggests when someone types "/", set when the bot starts (app.py).
COMMANDS = (
    ("start", "Start, or see the welcome again"),
    ("help", "What I can do, and these commands"),
    ("new", "Start a new topic when asking"),
    ("web", "A sign-in link for the web app"),
    ("delete", "Delete everything kept about you"),
    ("undo", "Undo a deletion within 3 days"),
)
HELP = (
    'Write what you spent the way you\'d tell a friend ("kopi 35rb"), send a receipt '
    "photo with a caption, or ask about your money.\n\n"
    + "\n".join(f"/{command} - {description}" for command, description in COMMANDS)
)
SLOW_DOWN = "That's a lot at once. Give it a few minutes and try again."  # rate_limited (D38)


def signin_link(web_url: str, token: str) -> str:
    """After `#`, so the token never reaches a server log or a link preview (D30)."""
    return (
        "Here's your sign-in link for Yosan's web app. It works once, for 10 minutes, "
        "and signs in whoever opens it, so don't share it:\n"
        f"{web_url.rstrip('/')}/#signin={token}"
    )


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
JOIN_REQUESTED = "Asked to join the business. You can use it as soon as you're approved."
ALREADY_MEMBER = "You've already asked to join that business, or you're in it."
INVITE_INVALID = "That invite link doesn't work any more. Ask the business's owner for a new one."
SENSITIVE = (
    "That looks like a card or account number, so I didn't save anything. "
    "Leave it out and try again."
)
FOREIGN_CURRENCY = (
    "I read rupiah, and yen in your own notes but not a business's, so I didn't save that."
)
UNCLEAR_CURRENCY = (
    "I couldn't tell whether that's rupiah or yen, so I didn't save it. "
    "Write Rp or ¥ next to the amount."
)
# Why a message has no draft, for the reasons a person can act on; the rest get UNREADABLE.
UNREADABLE_BECAUSE = {"foreign_currency": FOREIGN_CURRENCY, "unclear_currency": UNCLEAR_CURRENCY}
UNREADABLE = "I couldn't read an amount I'm sure of, so I didn't save that. Try \"kopi 35rb\"."
PHOTO_NEEDS_CAPTION = (
    'Add a caption such as "struk indomaret 85rb" so I know which entry the photo belongs to.'
)
CHOOSE_CATEGORY = "Which category? Yosan will remember it for next time."
ASK_AMOUNT = 'What\'s the right amount? For example "35rb", or "1200" on a yen entry.'
AMOUNT_NOT_READ = (
    'I couldn\'t read that as one amount. Try again, for example "35rb", or "1200" for yen.'
)
DISCARDED = "Okay, not saved."
DRAFT_GONE = "That draft is gone. Write the entry again?"
ALREADY_SAVED = "That entry is already saved."
ALREADY_DISCARDED = "That draft was already turned down, so nothing was saved."
ANSWER_FAILED = "Sorry, I couldn't answer that just now. Please try again."
THINKING = "…"
DELETE_ASK = "Delete everything Yosan keeps about you? You can undo it for 3 days."
DELETE_NOT_DONE = "Nothing was deleted."
UNDONE = "Undone: your data stays."
NOTHING_TO_UNDO = "There's no deletion to undo."
NEW_TOPIC = "New topic: I'll answer from here without the earlier questions."


def money(amount_minor: int, currency: str = "IDR") -> str:
    """Whole units as people write them: Rp35.000 for rupiah, ¥1,200 for yen (D39)."""
    if currency == "JPY":
        return f"¥{amount_minor:,}"
    return "Rp" + f"{amount_minor:,}".replace(",", ".")


# A person whose home is yen wrote "25rb": the draft says it was read as rupiah (D39).
IMPLIED_RUPIAH = " Read as rupiah from how you wrote it; for yen, write ¥."


def draft_text(draft: dict[str, Any]) -> str:
    kind = "Income" if draft["direction"] == "income" else "Spent"
    if draft["amount_minor"] is None:
        return f"{draft['transaction_name']}: which amount did you mean?"
    amount = money(draft["amount_minor"], draft["currency"])
    when = draft["occurred_on"]
    note = IMPLIED_RUPIAH if draft.get("confirm_currency") else ""
    name, category = draft["transaction_name"], draft["category"]
    return f"{kind}: {name}, {amount} ({category}), {when}.{note} Save it?"


def draft_buttons(draft: dict[str, Any]) -> InlineKeyboardMarkup:
    draft_id = draft["draft_id"]
    if draft["amount_minor"] is None:
        choices = [
            InlineKeyboardButton(
                text=money(choice, draft["currency"]), callback_data=f"pick:{draft_id}:{choice}"
            )
            for choice in draft["amount_choices"]
        ]
        return InlineKeyboardMarkup(inline_keyboard=[choices, [_discard_button(draft_id)]])
    row = [
        InlineKeyboardButton(text="✅ Save", callback_data=f"save:{draft_id}"),
        InlineKeyboardButton(text="✏️ Amount", callback_data=f"edit:{draft_id}:{draft['currency']}"),
        InlineKeyboardButton(
            text="🏷️ Category", callback_data=f"cats:{draft_id}:{draft['direction']}"
        ),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row, [_discard_button(draft_id)]])


CATEGORIES_PER_ROW = 3


def category_buttons(draft_id: str, direction: str) -> InlineKeyboardMarkup:
    """One button per category; a tap saves the draft in it, and Yosan remembers (D31)."""
    choices = INCOME_CATEGORIES if direction == "income" else SPENDING_CATEGORIES
    buttons = [
        InlineKeyboardButton(text=choice, callback_data=f"cat:{draft_id}:{choice}")
        for choice in choices
    ]
    rows = [
        buttons[start : start + CATEGORIES_PER_ROW]
        for start in range(0, len(buttons), CATEGORIES_PER_ROW)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[*rows, [_discard_button(draft_id)]])


def _discard_button(draft_id: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text="✖ Don't save", callback_data=f"drop:{draft_id}")


def saved_text(entry: dict[str, Any], has_photo: bool) -> str:
    photo = " with the photo" if has_photo else ""
    amount = money(entry["amount_minor"], entry.get("currency", "IDR"))
    return f"Saved{photo}: {entry['transaction_name']}, {amount}."


def gone_text(result: dict[str, Any]) -> str:
    """Why a draft's button did nothing: it was saved or turned down already, perhaps on the
    web (D37), or it's simply gone."""
    outcome, entry = result.get("outcome"), result.get("entry")
    if outcome == "saved" and entry is not None:
        saved: dict[str, Any] = entry
        amount = money(saved["amount_minor"], saved.get("currency", "IDR"))
        return f"Already saved: {saved['transaction_name']}, {amount}."
    if outcome == "saved":
        return ALREADY_SAVED  # saved, and the entry deleted since
    if outcome == "discarded":
        return ALREADY_DISCARDED
    return DRAFT_GONE


def without_citations(answer: str) -> str:
    """The [entry:<id>] markers are for Yosan's grounding check, not for people."""
    return CITATION.sub("", answer).strip()


def delete_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Delete my data", callback_data="delete:yes"),
                InlineKeyboardButton(text="Keep it", callback_data="delete:no"),
            ]
        ]
    )


def deletion_pending(delete_after: str) -> str:
    day = delete_after[:10]
    return f"Yosan stopped using your data. It will be deleted after {day}; send /undo to keep it."
