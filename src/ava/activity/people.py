"""Proses Yosan's people: for the window, each person's requests, how many entries they
saved, and how many were refused or failed (D33, 2026-12-08). Everyone comes with their
user id, so the admin can pick anyone to see only their requests (metadata, unless they
may show in full). Only the admin shows by name (activity/details.py: shown_people).
"""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.details import shown_people
from ava.activity.overview import TAG_LENGTH
from ava.api.activity_models import PersonActivityResponse
from ava.metadata.tables import requests

MAX_PEOPLE = 50  # the most active first; enough for a test version open by invitation


async def people_summary(
    connection: AsyncConnection, since: datetime, admin_id: uuid.UUID | None
) -> list[PersonActivityResponse]:
    """Each person with requests since `since`: their counts, the most active first."""
    saved = func.count().filter(requests.c.kind == "confirm", requests.c.status == "succeeded")
    rows = (
        await connection.execute(
            select(
                requests.c.user_id,
                func.count().label("requests"),
                saved.label("saved"),
                func.count().filter(requests.c.status == "refused").label("refused"),
                func.count().filter(requests.c.status == "failed").label("failed"),
            )
            .where(requests.c.started_at >= since, requests.c.user_id.is_not(None))
            .group_by(requests.c.user_id)
            .order_by(func.count().desc())
            .limit(MAX_PEOPLE)
        )
    ).mappings()
    counted = list(rows)
    user_ids = {row["user_id"] for row in counted}
    names = await shown_people(connection, admin_id, user_ids) if admin_id else {}
    return [
        PersonActivityResponse(
            who=row["user_id"].hex[:TAG_LENGTH],
            user_id=row["user_id"],
            person=names.get(row["user_id"]),
            requests=row["requests"],
            saved=row["saved"],
            refused=row["refused"],
            failed=row["failed"],
        )
        for row in counted
    ]
