"""A person's home currency, rupiah or yen (D39).

GET /v1/people/{user_id}/home-currency    the currency their plain digits are read in
PUT /v1/people/{user_id}/home-currency    change it; only new entries follow

Like accepting the agreement, this needs only a known person: a newcomer still
waiting for approval answers the bot's question about it (D23, D35).
"""

import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ava.api_shared import CallerKey, require_caller, state_of
from ava.gates import is_pending_deletion
from ava.owners import home_currency_of, set_home_currency
from ava.parsing.amount import Currency

router = APIRouter()
NOT_FOUND = 404


class HomeCurrencyBody(BaseModel):
    home_currency: Currency


def _unknown_person() -> HTTPException:
    return HTTPException(status_code=NOT_FOUND, detail="no Ava user with this id")


@router.get("/v1/people/{user_id}/home-currency")
async def read_home_currency(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.connect() as connection:
        currency = await home_currency_of(connection, user_id)
    if currency is None:
        raise _unknown_person()
    return {"home_currency": currency.value}


@router.put("/v1/people/{user_id}/home-currency")
async def change_home_currency(
    request: Request, user_id: uuid.UUID, body: HomeCurrencyBody, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        if await is_pending_deletion(connection, user_id):
            raise _unknown_person()
        if not await set_home_currency(connection, user_id, body.home_currency):
            raise _unknown_person()
    return {"home_currency": body.home_currency.value}
