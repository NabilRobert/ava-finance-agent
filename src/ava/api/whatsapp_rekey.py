"""The WhatsApp service's startup clean-up of rows still keyed by a number (bug hunts 115, 118).

GET  /v1/whatsapp/number-rows          the numbers due a lookup (never asked, or asked over a
                                       day ago), for the service to ask WAHA which LID holds each
POST /v1/whatsapp/number-rows/rekeys   what WAHA answered: rows move onto their LID; one whose
                                       number is another account's is left and flagged; counts
                                       back, with the Yosan ids of rows the admin is to be told of

Behind the caller key like every route. The first is the one route that returns phone
numbers, and only these: the service needs them to ask WAHA, and the numbers are already in
the rows' own ids. A database error answers 503 and is logged by its type alone: its text
and the engine's traceback would carry the numbers and LIDs (ava/whatsapp/rekey.py).
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from ava.api.shared import state_of
from ava.whatsapp.rekey import RekeyOutcome, number_phones, rekey_known_lids
from ava.whatsapp.waha_lids import LID_PATTERN

router = APIRouter()
log = logging.getLogger(__name__)

Phone = Annotated[str, Field(pattern=r"^\d{6,15}$")]
Lid = Annotated[str, Field(pattern=LID_PATTERN.pattern)]
MAX_NUMBER_ROWS = 10_000  # far past the 1,000 people Yosan plans for (yosan-near-zero-budget)
UNAVAILABLE = 503


class NumberRowsResponse(BaseModel):
    phones: list[str]


class RekeyBody(BaseModel):
    # A phone to the LID WAHA pairs with it, or None when WAHA knows none.
    lids: dict[Phone, Lid | None] = Field(max_length=MAX_NUMBER_ROWS)
    failed: list[Phone] = Field(default_factory=list[str], max_length=MAX_NUMBER_ROWS)


class FlaggedRowResponse(BaseModel):
    """A row left in place: its number's LID or phone is another account's."""

    user_id: uuid.UUID  # the row's account
    blocking_user_id: uuid.UUID  # the account holding its number's LID or phone


class RekeyResponse(BaseModel):
    counts: dict[RekeyOutcome, int]  # every outcome, 0 included
    flagged: list[FlaggedRowResponse]  # rows the admin hasn't been told of before


def _database_refused(error: SQLAlchemyError) -> HTTPException:
    log.warning("whatsapp_rekey_database_error error_type=%s", type(error).__name__)
    return HTTPException(status_code=UNAVAILABLE, detail="the database refused; nothing moved")


@router.get("/v1/whatsapp/number-rows", response_model=NumberRowsResponse)
async def read_number_rows(request: Request) -> NumberRowsResponse:
    try:
        async with state_of(request).engine.begin() as connection:
            phones = await number_phones(connection, datetime.now(UTC))
    except SQLAlchemyError as error:
        raise _database_refused(error) from None
    return NumberRowsResponse(phones=phones)


@router.post("/v1/whatsapp/number-rows/rekeys", response_model=RekeyResponse)
async def rekey(request: Request, body: RekeyBody) -> RekeyResponse:
    try:
        async with state_of(request).engine.begin() as connection:
            result, flagged = await rekey_known_lids(
                connection, body.lids, body.failed, datetime.now(UTC)
            )
    except SQLAlchemyError as error:
        raise _database_refused(error) from None
    return RekeyResponse(
        counts={outcome: result.outcomes[outcome] for outcome in RekeyOutcome},
        flagged=[
            FlaggedRowResponse(user_id=row.user_id, blocking_user_id=row.blocking_user_id)
            for row in flagged
        ],
    )
