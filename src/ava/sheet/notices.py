"""Telling a person once that their sheet was lost (design, section 3): Google said not
found or no edit access, so Yosan stopped writing, and someone who only uses Telegram never
sees the web card.

The bot asks for `lost_to_tell` every minute, sends one message each and calls `mark_told`
with the loss's own time. A loss is told again only if it is a new one, after the sheet was
shared again (migration 0040). A retry that fails is answered on the spot, so it is marked
told there (`ava/sheet/retry.py`) and never sent twice.

Someone with only WhatsApp is told with their next reply instead (D120), through the notices
route (ava/api/whatsapp_notices.py): `owed_lost_sheet` reads, `mark_told` marks.

Only people Yosan may write to are listed: approved, on Telegram, not frozen, and not waiting
out a deletion. One frozen for not paying (D160) is told once the account is open again.
Nothing here reads the sheet's id.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetStatus, sheet_connections
from ava.content.tables import users
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.offered_languages import handed_out_language
from ava.people.freezing import not_frozen
from ava.plans.plan_on import is_frozen_for_not_paying
from ava.request.gates import not_pending


@dataclass(frozen=True)
class LostSheet:
    user_id: uuid.UUID
    telegram_user_id: int
    language: str
    lost_reason: str | None  # a SheetsError kind: "not_found" or "forbidden"
    lost_at: datetime

    def as_json(self) -> dict[str, object]:
        return {
            "user_id": str(self.user_id),
            "telegram_user_id": self.telegram_user_id,
            "language": self.language,
            "lost_reason": self.lost_reason,
            "lost_at": self.lost_at.astimezone(UTC).isoformat(),
        }


async def lost_to_tell(
    connection: AsyncConnection, now: datetime, *, starts_on: date | None
) -> list[LostSheet]:
    """Every loss not told yet, oldest first, for people the bot can reach. `starts_on` is the
    plans' start (AVA_PLANS_START_ON); None: plans off."""
    listed = func.lost_sheets_to_tell().table_valued("user_id", "lost_at", "lost_reason")
    losses = (await connection.execute(select(listed))).all()
    if not losses:
        return []
    reachable = await connection.execute(
        select(users.c.user_id, users.c.telegram_user_id, handed_out_language()).where(
            users.c.user_id.in_([loss.user_id for loss in losses]),
            users.c.approval_status == ApprovalStatus.APPROVED,
            users.c.telegram_user_id.is_not(None),
            not_pending(OwnerKind.USER, users.c.user_id),
            not_frozen(users.c.user_id),  # nothing about a sheet while frozen (D102)
        )
    )
    people = {person.user_id: person for person in reachable.all()}
    found: list[LostSheet] = []
    for loss in losses:
        person = people.get(loss.user_id)
        if person is None:
            continue
        if await is_frozen_for_not_paying(connection, loss.user_id, now, starts_on):
            continue
        found.append(
            LostSheet(
                user_id=loss.user_id,
                telegram_user_id=person.telegram_user_id,
                language=person.language,
                lost_reason=loss.lost_reason,
                lost_at=loss.lost_at,
            )
        )
    return found


@dataclass(frozen=True)
class OwedLoss:
    lost_at: datetime  # which loss it tells of
    reason: str | None  # as LostSheet.lost_reason


async def owed_lost_sheet(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, *, starts_on: date | None
) -> OwedLoss | None:
    """The person's own loss, not told yet; None when there is none, or while frozen (D102,
    D160).
    Asked only for someone without Telegram (whatsapp/reply.py): the bot tells the others."""
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
    lost, told = sheet_connections.c.lost_at, sheet_connections.c.lost_told_at
    found = await connection.execute(
        select(lost, sheet_connections.c.lost_reason).where(
            sheet_connections.c.user_id == user_id,
            sheet_connections.c.status == SheetStatus.LOST,
            lost.is_not(None),
            or_(told.is_(None), told < lost),
            not_frozen(sheet_connections.c.user_id),
        )
    )
    row = found.first()
    if row is None or await is_frozen_for_not_paying(connection, user_id, now, starts_on):
        return None
    return OwedLoss(row.lost_at, row.lost_reason)


async def mark_told(connection: AsyncConnection, user_id: uuid.UUID, lost_at: datetime) -> bool:
    """The loss at `lost_at` was told. False when that loss is no longer the sheet's: it was
    shared again, replaced or disconnected in between, so there's nothing to mark."""
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
    marked = await connection.execute(
        update(sheet_connections)
        .where(
            sheet_connections.c.user_id == user_id,
            sheet_connections.c.status == SheetStatus.LOST,
            sheet_connections.c.lost_at == lost_at,
        )
        .values(lost_told_at=lost_at)
    )
    return marked.rowcount > 0
