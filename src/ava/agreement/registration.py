"""Who a Telegram account is, with the agreement first (D21, D23, D35).

A newcomer is registered only together with their acceptance, in one
transaction: until they accept, Ava stores nothing about them, not their
Telegram id and not the name the admin would see. Someone already in Ava may
still owe an acceptance (an older version, or they joined before the
agreement); `needs_agreement` says so, and the gates refuse them until then.

A newcomer whose Telegram id is on the blocked list (D91) is answered as declined and never
registered: the bot stays silent to them, as to anyone blocked.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import NotRequired, TypedDict

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import has_accepted, record_acceptance
from ava.deletion.blocked_list import Identifier, IdentifierKind, blocked_list_key, is_blocked
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus
from ava.people.approvals import TelegramPerson, find_telegram_user, register_telegram_user
from ava.people.setup import setup_state
from ava.plans.free_month_list import note_if_free_month_used

UNREGISTERED = "unregistered"  # a newcomer who hasn't accepted: nothing of theirs is kept
BLOCKED = ApprovalStatus.DECLINED.value  # what the bot already stays silent to


@dataclass(frozen=True)
class Acceptance:
    version: int
    channel: AgreementChannel


class TelegramPersonJson(TypedDict):
    """Who a Telegram account is in Ava; the setup fields only for someone registered."""

    user_id: str | None  # None: blocked, or not registered until they accept
    status: str  # approved, pending, declined, or unregistered (not accepted yet)
    is_new: bool  # registered just now
    needs_agreement: bool
    needs_setup: NotRequired[bool]
    chosen_language: NotRequired[str | None]  # None: no language chosen in the setup


class StaleAgreementError(Exception):
    """The person accepted a version older than the one Ava shows now."""


async def person_with_agreement(
    connection: AsyncConnection,
    person: TelegramPerson,
    acceptance: Acceptance | None,
    now: datetime,
    master_key: bytes,
) -> TelegramPersonJson:
    """The person's user id, approval status, and whether they still owe an acceptance."""
    if acceptance is not None and acceptance.version != CURRENT_VERSION:
        raise StaleAgreementError  # nobody accepts a text they weren't shown
    found = await find_telegram_user(connection, person.telegram_user_id)
    if found is None and await _is_listed(connection, master_key, person.telegram_user_id):
        return {"user_id": None, "status": BLOCKED, "is_new": False, "needs_agreement": False}
    if found is None and acceptance is None:
        return {"user_id": None, "status": UNREGISTERED, "is_new": False, "needs_agreement": True}
    registration = await register_telegram_user(connection, person, now)
    if registration.is_new:  # D160: a Telegram that had a free month gets none again
        await note_if_free_month_used(connection, master_key, registration.user_id, now)
    if acceptance is not None:
        await record_acceptance(
            connection, registration.user_id, acceptance.version, acceptance.channel, now
        )
    needs_agreement = not await has_accepted(connection, registration.user_id)
    setup = await setup_state(connection, registration.user_id)
    return {
        "user_id": str(registration.user_id),
        "status": registration.status.value,
        "is_new": registration.is_new,
        "needs_agreement": needs_agreement,
        "needs_setup": setup["needs_setup"],
        "chosen_language": setup["chosen_language"],
    }


async def _is_listed(connection: AsyncConnection, master_key: bytes, telegram_id: int) -> bool:
    telegram = Identifier(IdentifierKind.TELEGRAM, str(telegram_id))
    return await is_blocked(connection, blocked_list_key(master_key), [telegram])
