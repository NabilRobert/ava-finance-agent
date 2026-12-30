"""Ava's route for a thumbs up or down on an answer (A7; src/ava/ask/answer_feedback.py).

POST /v1/questions/{request_id}/feedback   keep the thumb; the newest one counts

The bot and the web back end call it for the person who asked; the gates run as on any
request, and an answer that isn't theirs gets the same 404 as one that doesn't exist, so
the route says nothing about other people's requests.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.api.question_models import FeedbackResponse
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.ask.answer_feedback import Thumb, rate_answer
from ava.ask.rule_signs import rule_of_request
from ava.metadata.vocabulary import Rating
from ava.request.gates import Admission

NOT_FOUND = 404

router = APIRouter()


class FeedbackBody(BaseModel):
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    rating: Rating


@router.post("/v1/questions/{request_id}/feedback", response_model=FeedbackResponse)
async def rate(
    request: Request, request_id: uuid.UUID, body: FeedbackBody, caller_key: CallerKey = None
) -> FeedbackResponse | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    thumb = Thumb(body.user_id, body.business_id, request_id, body.rating)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "record", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        if not await rate_answer(connection, thumb, datetime.now(UTC)):
            detail = "no answered question of yours has this request id"
            return JSONResponse({"detail": detail}, status_code=NOT_FOUND)
        rule = await rule_of_request(connection, request_id)
    watch = state_of(request).services.rule_watch
    if watch is not None and body.rating == Rating.DOWN:  # a 👎 may switch its rule off (D157)
        watch.review_soon(state_of(request).engine, rule)
    return FeedbackResponse(status="rated", rating=body.rating.value)
