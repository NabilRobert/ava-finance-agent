"""Proses Yosan by category (D33, 2026-12-08): the requests that came to one category.

A request's category is content, not metadata: it lives in the person's draft and entry
(activity_details.py). So only requests that may show in full can be found by category,
the admin's own and those of people on agreement v3. Everyone else's stay out of a
category's list, even when they match: finding them there would tell what they spent on.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity_details import SHOWN_FROM_VERSION
from ava.content.agreement_tables import agreement_acceptances

# Requests read to fill a page of one category: the route's most (api_activity.py:
# MAX_REQUESTS). A category that is rare in a busy week may show fewer than are there.
CATEGORY_SCAN = 200


async def everyone_shown(connection: AsyncConnection, admin_id: uuid.UUID) -> set[uuid.UUID]:
    """The people whose requests may show in full: the admin, and everyone on v3."""
    rows = await connection.execute(
        select(agreement_acceptances.c.user_id)
        .where(agreement_acceptances.c.version >= SHOWN_FROM_VERSION)
        .distinct()
    )
    return set(rows.scalars()) | {admin_id}


def category_of(found: dict[str, Any]) -> str | None:
    """The category a request came to: the saved entry's, else the waiting draft's (with
    the admin's changes), else the one Yosan read from the message."""
    for part in ("entry", "draft", "read"):
        shape: dict[str, Any] = found.get(part) or {}
        category = shape.get("category")
        if category:
            return str(category)
    return None
