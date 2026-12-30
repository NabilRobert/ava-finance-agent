"""POST /v1/deletion-day/told: a frozen reply that named the deletion day reached the person
(D160). The chats call it after the send went, never before: only a day that arrived counts
toward the 7 days someone knows before their account is deleted.

The body is what the refusal carried (request/gates.py: RefusedError.unpaid_fields), so the day
is kept with the payment decision its text was written after (plans/unpaid_facts.py).
"""

import logging
import uuid
from datetime import UTC, date, datetime
from typing import Final

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from ava.api.shared import state_of
from ava.plans.unpaid_decision import DayTold
from ava.plans.unpaid_facts import record_day_told

log: Final = logging.getLogger("ava.api.deletion_day")
router = APIRouter()
NO_CONTENT: Final = 204


class DeletionDayBody(BaseModel):
    user_id: uuid.UUID
    deleted_on: date  # the day the reply named
    turned_down_at: datetime | None  # None: no payment was turned down


@router.post("/v1/deletion-day/told", status_code=NO_CONTENT)
async def deletion_day_told(request: Request, body: DeletionDayBody) -> Response:
    told = DayTold(datetime.now(UTC), body.deleted_on, False, turned_down_at=body.turned_down_at)
    try:
        async with state_of(request).engine.begin() as connection:
            await record_day_told(connection, body.user_id, told)
    except IntegrityError:
        log.info("deletion_day_told_to_nobody")  # deleted while the reply was on its way
    return Response(status_code=NO_CONTENT)
