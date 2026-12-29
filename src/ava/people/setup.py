"""The first setup after approval (D43): language, home currency, the daily summary's time
and the person's time zone, answered once on Telegram or the web, or skipped.

Every value has a default already (Telegram's language, rupiah, 00:01, Jakarta), so
skipping changes nothing but `setup_done_at`, which stops both front ends offering it
again. Everything can be changed later on the Account page. The time zones offered are
codes people know; each maps to the zone Ava keeps.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, time
from typing import Final, Literal, TypedDict, TypeGuard

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.offered_languages import handed_out_language, offered_or_fallback
from ava.parsing.amount import Currency

type TimeZoneCode = Literal["WIB", "WITA", "WIT", "JST"]  # the keys of TIME_ZONES
# The codes on the buttons and the IANA zones kept (users.time_zone, read by owners.py).
TIME_ZONES: Final[dict[str, str]] = {
    "WIB": "Asia/Jakarta",
    "WITA": "Asia/Makassar",
    "WIT": "Asia/Jayapura",
    "JST": "Asia/Tokyo",
}


def is_zone_code(code: str) -> TypeGuard[TimeZoneCode]:
    return code in TIME_ZONES


@dataclass(frozen=True)
class SetupChoices:
    """What the person answered; None for a step they left as it was."""

    language: str | None = None
    home_currency: Currency | None = None
    summary_at: time | None = None
    is_summary_enabled: bool | None = None
    time_zone_code: str | None = None


class SetupState(TypedDict):
    """The setup fields of the person responses (GET /v1/people/telegram/{id} and others)."""

    needs_setup: bool  # approved and neither finished nor skipped the setup
    chosen_language: str | None  # None until they pick one in the setup or on Account


class SetupChanges(TypedDict, total=False):
    """The `users` columns a setup changes; a step left as it was is absent."""

    language: str
    language_chosen: bool
    home_currency: Currency
    summary_time: time
    summary_enabled: bool
    time_zone: str  # the IANA zone kept, from TIME_ZONES


class PersonReach(TypedDict):
    """Where to tell a person something on Telegram (GET /v1/people/{user_id}/reach)."""

    telegram_user_id: int | None  # None without Telegram, or for no such person
    language: str | None  # None for no such person
    time_zone: str | None  # None for no such person


async def setup_state(connection: AsyncConnection, user_id: uuid.UUID) -> SetupState:
    """For the person responses: whether to offer the setup, and a language they chose."""
    row = (
        await connection.execute(
            select(
                users.c.approval_status,
                users.c.setup_done_at,
                handed_out_language(),
                users.c.language_chosen,
            ).where(users.c.user_id == user_id)
        )
    ).first()
    if row is None:
        return {"needs_setup": False, "chosen_language": None}
    is_approved = row.approval_status == ApprovalStatus.APPROVED
    return {
        "needs_setup": is_approved and row.setup_done_at is None,
        # A saved language no longer offered reads as English; the saved value stays (D154).
        "chosen_language": offered_or_fallback(row.language) if row.language_chosen else None,
    }


def _changes(choices: SetupChoices) -> SetupChanges:
    changes: SetupChanges = {}
    if choices.language is not None:
        changes.update(language=choices.language, language_chosen=True)
    if choices.home_currency is not None:
        changes["home_currency"] = choices.home_currency
    if choices.summary_at is not None:
        changes["summary_time"] = choices.summary_at.replace(second=0, microsecond=0)
    if choices.is_summary_enabled is not None:
        changes["summary_enabled"] = choices.is_summary_enabled
    if choices.time_zone_code is not None:
        changes["time_zone"] = TIME_ZONES[choices.time_zone_code]
    return changes


async def finish_setup(
    connection: AsyncConnection, user_id: uuid.UUID, choices: SetupChoices, now: datetime
) -> bool:
    """Keeps the answers and marks the setup done; False when there is no such person."""
    finished = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id)
        .values(**_changes(choices), setup_done_at=now)
    )
    return finished.rowcount > 0


async def reach_of(connection: AsyncConnection, user_id: uuid.UUID) -> PersonReach:
    """Where to tell the person something on Telegram: their id, the language to write in,
    and their time zone for any time the message shows (the setup, a sign-in notice)."""
    row = (
        await connection.execute(
            select(users.c.telegram_user_id, handed_out_language(), users.c.time_zone).where(
                users.c.user_id == user_id
            )
        )
    ).first()
    if row is None:
        return {"telegram_user_id": None, "language": None, "time_zone": None}
    return {
        "telegram_user_id": row.telegram_user_id,
        "language": None if row.language is None else offered_or_fallback(row.language),
        "time_zone": row.time_zone,
    }
