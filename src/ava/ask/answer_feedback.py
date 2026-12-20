"""Thumbs up or down on an answer (A7): a person rates an answer to their own question, in
the scope they asked it (personal, or one business), and may change their mind; the
newest thumb is the one kept (metadata/writer.py: record_feedback). Feedback is metadata,
like the request it rates: the pipeline reads it for the dashboard's thumbs-up share, and
it goes when the request does.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.metadata.records import FeedbackRecord
from ava.metadata.tables import feedback, requests
from ava.metadata.vocabulary import Rating, RequestKind, RequestStatus
from ava.metadata.writer import record_feedback


@dataclass(frozen=True)
class Thumb:
    """Who rates which answer, in which scope, and how."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None
    request_id: uuid.UUID
    rating: Rating


async def _is_their_answer(connection: AsyncConnection, thumb: Thumb) -> bool:
    """True for a question this person asked in this scope that Yosan answered. Anything
    else (someone else's, a refusal, a failure, a draft) can't be rated."""
    in_scope = (
        requests.c.business_id.is_(None)
        if thumb.business_id is None
        else requests.c.business_id == thumb.business_id
    )
    found = await connection.scalar(
        select(requests.c.request_id).where(
            requests.c.request_id == thumb.request_id,
            requests.c.user_id == thumb.user_id,
            in_scope,
            requests.c.kind == RequestKind.ASK,
            requests.c.status == RequestStatus.SUCCEEDED,
        )
    )
    return found is not None


async def rate_answer(connection: AsyncConnection, thumb: Thumb, at: datetime) -> bool:
    """Keeps the thumb; False, keeping nothing, when it isn't their answered question."""
    if not await _is_their_answer(connection, thumb):
        return False
    record = FeedbackRecord(request_id=thumb.request_id, rating=thumb.rating, updated_at=at)
    await record_feedback(connection, [record])
    return True


async def ratings_for(
    connection: AsyncConnection, request_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """The thumb kept for each of these answers that has one, so a page can show it again."""
    wanted = list(request_ids)
    if not wanted:
        return {}
    rows = await connection.execute(
        select(feedback.c.request_id, feedback.c.rating).where(feedback.c.request_id.in_(wanted))
    )
    return {request_id: str(rating) for request_id, rating in rows.all()}
