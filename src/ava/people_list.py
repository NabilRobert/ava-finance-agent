"""The people the admin approved, for the Admin page's list and local sign-in (D23).

Each person's user id, the short tag Proses Yosan shows, when they joined, the newest
agreement version they accepted, and whether they use Telegram. Names follow the privacy
notice: a person's Telegram name and @username are shown only to them, so only the
viewer's own come back here.
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity import TAG_LENGTH
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus

MAX_PEOPLE = 200  # an invitation-only test version; more would need paging


async def approved_people(
    connection: AsyncConnection, viewer_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    """Everyone approved, newest first."""
    newest_version = (
        select(func.max(agreement_acceptances.c.version))
        .where(agreement_acceptances.c.user_id == users.c.user_id)
        .scalar_subquery()
    )
    rows = await connection.execute(
        select(
            users.c.user_id,
            users.c.created_at,
            users.c.display_name,
            users.c.username,
            users.c.telegram_user_id.is_not(None).label("has_telegram"),
            newest_version.label("agreement_version"),
        )
        .where(users.c.approval_status == ApprovalStatus.APPROVED)
        .order_by(users.c.created_at.desc())
        .limit(MAX_PEOPLE)
    )
    return [_shown(row, viewer_id) for row in rows]


def _shown(row: Any, viewer_id: uuid.UUID | None) -> dict[str, Any]:
    is_viewer = row.user_id == viewer_id
    return {
        "user_id": str(row.user_id),
        "who": row.user_id.hex[:TAG_LENGTH],
        "joined_at": row.created_at,
        "agreement_version": row.agreement_version,
        "has_telegram": bool(row.has_telegram),
        "is_you": is_viewer,
        "display_name": row.display_name if is_viewer else None,
        "username": row.username if is_viewer else None,
    }
