"""Who a Telegram account is, with the agreement first (D21, D23, D35).

A newcomer is registered only together with their acceptance, in one
transaction: until they accept, Ava stores nothing about them, not their
Telegram id and not the name the admin would see. Someone already in Ava may
still owe an acceptance (an older version, or they joined before the
agreement); `needs_agreement` says so, and the gates refuse them until then.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import has_accepted, record_acceptance
from ava.approvals import TelegramPerson, find_telegram_user, register_telegram_user
from ava.metadata.vocabulary import AgreementChannel
from ava.setup import setup_state

UNREGISTERED = "unregistered"  # a newcomer who hasn't accepted: nothing of theirs is kept


@dataclass(frozen=True)
class Acceptance:
    version: int
    channel: AgreementChannel


class StaleAgreementError(Exception):
    """The person accepted a version older than the one Ava shows now."""


async def person_with_agreement(
    connection: AsyncConnection,
    person: TelegramPerson,
    acceptance: Acceptance | None,
    now: datetime,
) -> dict[str, Any]:
    """The person's user id, approval status, and whether they still owe an acceptance."""
    if acceptance is not None and acceptance.version != CURRENT_VERSION:
        raise StaleAgreementError  # nobody accepts a text they weren't shown
    found = await find_telegram_user(connection, person.telegram_user_id)
    if found is None and acceptance is None:
        return {"user_id": None, "status": UNREGISTERED, "is_new": False, "needs_agreement": True}
    registration = await register_telegram_user(connection, person, now)
    if acceptance is not None:
        await record_acceptance(
            connection, registration.user_id, acceptance.version, acceptance.channel, now
        )
    return {
        "user_id": str(registration.user_id),
        "status": registration.status.value,
        "is_new": registration.is_new,
        "needs_agreement": not await has_accepted(connection, registration.user_id),
        **await setup_state(connection, registration.user_id),
    }
