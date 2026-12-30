"""The people on the Admin page's list (D23): everyone approved, and everyone blocked while
their data still exists (D91).

Each person's user id, the short tag Proses Yosan shows, when they joined, the newest
agreement version they accepted, whether they use Telegram, whether they're blocked, and
when their data is deleted if a deletion is pending (D91). Names follow the privacy
notice: from v5 it says the operator sees a person's Telegram name and @username (D48), so
they come back for people on v5 and for the viewer; anyone still on v4 stays a tag.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.overview import TAG_LENGTH
from ava.agreement import NAMES_SHOWN_FROM_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import pending_deletions, users
from ava.metadata.vocabulary import ApprovalStatus, DeletionRequester, OwnerKind
from ava.plans.named_days import NamedDays, named_days
from ava.plans.unpaid_facts import unpaid_facts

# What the page calls each listed status: a declined person is one the admin blocked (D91).
type ShownStatus = Literal["approved", "blocked"]

MAX_PEOPLE = 200  # an invitation-only test version; more would need paging
LISTED = (ApprovalStatus.APPROVED, ApprovalStatus.DECLINED)  # declined is the admin's Block
STATUS_SHOWN: Final[dict[ApprovalStatus, ShownStatus]] = {
    ApprovalStatus.APPROVED: "approved",
    ApprovalStatus.DECLINED: "blocked",
}

_NEWEST_VERSION = (
    select(func.max(agreement_acceptances.c.version))
    .where(agreement_acceptances.c.user_id == users.c.user_id)
    .scalar_subquery()
)
_PEOPLE = (
    select(
        users.c.user_id,
        users.c.created_at,
        users.c.display_name,
        users.c.username,
        users.c.telegram_user_id.is_not(None).label("has_telegram"),
        _NEWEST_VERSION.label("agreement_version"),
        users.c.approval_status,
        pending_deletions.c.delete_after,
        pending_deletions.c.requested_by,
        users.c.frozen_at,
        users.c.frozen_reason,
        users.c.is_test_user,
    )
    .outerjoin(
        pending_deletions,
        (pending_deletions.c.owner_kind == OwnerKind.USER)
        & (pending_deletions.c.owner_id == users.c.user_id),
    )
    .where(users.c.approval_status.in_(LISTED))
    .order_by(users.c.created_at.desc())
    .limit(MAX_PEOPLE)
)


@dataclass(frozen=True)
class ListedPerson:
    """One person on the Admin page's list."""

    user_id: uuid.UUID
    who: str  # the short tag Proses Yosan shows
    joined_at: datetime
    agreement_version: int | None  # None until they accept an agreement
    has_telegram: bool
    is_you: bool  # the admin viewing the list
    display_name: str | None  # None when the notice they accepted hides it, or they have none
    username: str | None  # None when hidden, as display_name, or their Telegram has no @name
    status: ShownStatus
    delete_after: datetime | None  # None while no deletion is pending
    # Who asked for the pending deletion: the person's own has no Undo (bug 74). None while
    # none is pending.
    deletion_requested_by: DeletionRequester | None
    frozen_at: datetime | None  # None while not frozen (D102)
    frozen_reason: str | None  # the admin's own words; None while not frozen
    is_test_user: bool  # D160: never pays, frozen or deleted for not paying
    # D160: the first day frozen for not paying, and the deletion day (plans/named_days.py,
    # so a proof turned down moves it). Both None for a test user, while plans are off, or
    # while a proof waits for the admin; the second alone while no day can be named.
    unpaid_frozen_on: date | None = None
    unpaid_deleted_on: date | None = None


async def listed_people(
    connection: AsyncConnection,
    viewer_id: uuid.UUID | None,
    *,
    starts_on: date | None,
    now: datetime,
) -> list[ListedPerson]:
    """Everyone approved or blocked, newest first. Each one's plan is worked out
    (named_days.py), at most MAX_PEOPLE times: a few small queries each, on the admin's page
    only."""
    listed: list[ListedPerson] = []
    for row in await connection.execute(_PEOPLE):
        unpaid = await _unpaid_shown(connection, row.user_id, now, starts_on)
        is_viewer = row.user_id == viewer_id
        is_named = is_viewer or (row.agreement_version or 0) >= NAMES_SHOWN_FROM_VERSION
        requested_by = None if row.requested_by is None else DeletionRequester(row.requested_by)
        listed.append(
            ListedPerson(
                user_id=row.user_id,
                who=row.user_id.hex[:TAG_LENGTH],
                joined_at=row.created_at,
                agreement_version=row.agreement_version,
                has_telegram=bool(row.has_telegram),
                is_you=is_viewer,
                display_name=row.display_name if is_named else None,
                username=row.username if is_named else None,
                status=STATUS_SHOWN[ApprovalStatus(row.approval_status)],
                delete_after=row.delete_after,
                deletion_requested_by=requested_by,
                frozen_at=row.frozen_at,
                frozen_reason=row.frozen_reason,
                is_test_user=row.is_test_user,
                unpaid_frozen_on=None if unpaid is None else unpaid.frozen_on,
                unpaid_deleted_on=None if unpaid is None else unpaid.deleted_on,
            )
        )
    return listed


async def _unpaid_shown(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> NamedDays | None:
    facts = await unpaid_facts(connection, user_id, now, starts_on)
    if facts.plan is None or facts.plan.is_payment_waiting:
        return None
    return named_days(facts)
