"""Thumbs up or down on an answer (A7): a person rates an answer to their own question, in
the scope they asked it (personal, or one business), and may change their mind; the
newest thumb is the one kept (metadata/writer.py: record_feedback). Feedback is metadata,
like the request it rates: the pipeline reads it for the dashboard's thumbs-up share, and
it goes when the request does.

An answer shown with the ⚠️ warning is rated too (bug 150). Ava records it as failed, so it
counts as a failure and stays out of the cache, and that status is left alone; but the person
read it, and their thumb on it is worth having. Its failed grounding check tells it apart from
a failure that showed no answer.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.metadata.records import FeedbackRecord
from ava.metadata.tables import feedback, requests, steps
from ava.metadata.vocabulary import ErrorType, Rating, RequestKind, RequestStatus, StepKind
from ava.metadata.writer import record_feedback


@dataclass(frozen=True)
class Thumb:
    """Who rates which answer, in which scope, and how."""

    user_id: uuid.UUID
    business_id: uuid.UUID | None
    request_id: uuid.UUID
    rating: Rating


def _was_shown() -> ColumnElement[bool]:
    """The request ended with an answer on screen: it succeeded, or it failed only because
    its answer wasn't tied to the entries (ask/record.py: conclude), which is then shown with
    the warning. A provider failure or a broken stream fails before that check, and a check
    that failed in another way showed no answer."""
    warned = exists().where(
        steps.c.request_id == requests.c.request_id,
        steps.c.step_kind == StepKind.GROUNDING_CHECK,
        steps.c.error_type == ErrorType.UNGROUNDED,
    )
    return or_(
        requests.c.status == RequestStatus.SUCCEEDED,
        and_(requests.c.status == RequestStatus.FAILED, warned),
    )


async def _is_their_answer(connection: AsyncConnection, thumb: Thumb) -> bool:
    """True for a question this person asked in this scope whose answer they saw. Anything
    else (someone else's, a refusal, a failure that showed nothing, a draft) can't be rated."""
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
            _was_shown(),
        )
    )
    return found is not None


async def rate_answer(connection: AsyncConnection, thumb: Thumb, at: datetime) -> bool:
    """Keeps the thumb; False, keeping nothing, when it isn't their answered question.
    The request's own status never changes: the failure counts and the cache depend on it."""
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
