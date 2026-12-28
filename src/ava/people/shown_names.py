"""Which of a person's names the admin sees (D48, D144): one rule for every admin page and
message: the people list, the activity pages, Pembayaran and its search, the proof message
and the admin's bell.

Always the short tag. The Telegram name and @username once the person accepted a version
that says the admin sees them (NAMES_SHOWN_FROM_VERSION). The Yosan username once they
accepted v11 (USERNAMES_SHOWN_FROM_VERSION). Shown in that order, Yosan username first, each
labelled, so the two usernames are never confused; the @telegram stays, as it is how the
admin can reach someone.
"""

import uuid
from dataclasses import dataclass
from typing import Final

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION

# The labels are the products' own names, the same in every language.
YOSAN_LABEL: Final = "Yosan"
TELEGRAM_LABEL: Final = "Telegram"
SEPARATOR: Final = " · "


@dataclass(frozen=True)
class ShownName:
    tag: str  # the short tag Proses Yosan shows, always
    yosan_username: str | None  # None before v11, or not set yet
    display_name: str | None  # Telegram's name; None before v5, or none given
    telegram_username: str | None  # Telegram's @username; None before v5, or none


def tag_of(user_id: uuid.UUID) -> str:
    return user_id.hex[:TAG_LENGTH]


def shown_name(
    user_id: uuid.UUID,
    yosan_username: str | None,
    display_name: str | None,
    telegram_username: str | None,
    agreement_version: int,
) -> ShownName:
    """What the admin may see of these, by the newest version the person accepted."""
    is_named = agreement_version >= NAMES_SHOWN_FROM_VERSION
    is_username_shown = agreement_version >= USERNAMES_SHOWN_FROM_VERSION
    return ShownName(
        tag=tag_of(user_id),
        yosan_username=yosan_username if is_username_shown else None,
        display_name=display_name if is_named else None,
        telegram_username=telegram_username if is_named else None,
    )


def shown_name_line(shown: ShownName) -> str:
    """One line for a message: "Yosan: citra2 · Telegram: Citra @citra_tg · #a1b2c3", whatever
    the names hold."""
    parts: list[str] = []
    if shown.yosan_username is not None:
        parts.append(f"{YOSAN_LABEL}: {shown.yosan_username}")
    telegram = [
        name for name in (shown.display_name, _at(shown.telegram_username)) if name is not None
    ]
    if telegram:
        parts.append(f"{TELEGRAM_LABEL}: {' '.join(telegram)}")
    parts.append(f"#{shown.tag}")
    # A Telegram name can hold a line break or a run of spaces: collapsed, so a name never
    # adds a line of its own to a message.
    return " ".join(SEPARATOR.join(parts).split())


def _at(telegram_username: str | None) -> str | None:
    return None if telegram_username is None else f"@{telegram_username}"
