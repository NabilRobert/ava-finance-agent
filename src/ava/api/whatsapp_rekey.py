"""The WhatsApp service's startup clean-up of rows still keyed by a number (bug hunt 115).

GET  /v1/whatsapp/number-rows          the numbers of those rows, for the service to ask
                                       WAHA which LID holds each now
POST /v1/whatsapp/number-rows/rekeys   what WAHA answered: the rows move onto their LID, or
                                       go when their number is another account's; counts back

Behind the caller key like every route. The first is the one route that returns phone
numbers, and only these: the service needs them to ask WAHA, and the numbers are already in
the rows' own ids. Nothing is logged but counts (ava/whatsapp/rekey.py).
"""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ava.api.shared import state_of
from ava.whatsapp.rekey import RekeyOutcome, number_phones, rekey_known_lids

router = APIRouter()

Phone = Annotated[str, Field(pattern=r"^\d{6,15}$")]
Lid = Annotated[str, Field(pattern=r"^[0-9A-Za-z._:-]{1,50}@lid$")]
MAX_NUMBER_ROWS = 10_000  # far past the 1,000 people Yosan plans for (yosan-near-zero-budget)


class NumberRowsResponse(BaseModel):
    phones: list[str]


class RekeyBody(BaseModel):
    # A phone to the LID WAHA pairs with it, or None when WAHA knows none. A phone the
    # service couldn't ask about is left out, and counts as a failed lookup.
    lids: dict[Phone, Lid | None] = Field(max_length=MAX_NUMBER_ROWS)


class RekeyResponse(BaseModel):
    counts: dict[RekeyOutcome, int]  # every outcome, 0 included


@router.get("/v1/whatsapp/number-rows", response_model=NumberRowsResponse)
async def read_number_rows(request: Request) -> NumberRowsResponse:
    async with state_of(request).engine.begin() as connection:
        return NumberRowsResponse(phones=await number_phones(connection))


@router.post("/v1/whatsapp/number-rows/rekeys", response_model=RekeyResponse)
async def rekey(request: Request, body: RekeyBody) -> RekeyResponse:
    async with state_of(request).engine.begin() as connection:
        outcomes = await rekey_known_lids(connection, body.lids)
    return RekeyResponse(counts={outcome: outcomes[outcome] for outcome in RekeyOutcome})
