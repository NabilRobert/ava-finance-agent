"""Ava's routes for the admin's free-month list (src/ava/plans/free_month_again.py, D161).

GET  /v1/admin/free-month-list             how many entries it holds
POST /v1/admin/free-month-list/removals    let who a typed id names have a free month again

Beside the blocked list's routes (people.py) and with their rules: both keys, only a count, as
the entries are fingerprints, and what was typed is never logged.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from ava.api.people import TypedIdentifier, admin_only
from ava.api.people_models import CountResponse, FreeMonthGivenResponse
from ava.api.shared import plans_start_of, state_of
from ava.plans.free_month_again import count_listed, give_free_month_again

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/admin/free-month-list", dependencies=[Depends(admin_only)])


@router.get("", response_model=CountResponse)
async def free_month_list(request: Request) -> CountResponse:
    async with state_of(request).engine.connect() as connection:
        return CountResponse(count=await count_listed(connection))


@router.post("/removals", response_model=FreeMonthGivenResponse)
async def give_again(request: Request, body: TypedIdentifier) -> FreeMonthGivenResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        given = await give_free_month_again(
            connection,
            state.keys.master_key,
            body.identifier,
            datetime.now(UTC),
            plans_start_of(request),
        )
    account = given.account
    log.info(
        "the admin removed %d free-month entries (account: %s)",
        given.removed,
        account.outcome.value,
    )
    return FreeMonthGivenResponse(
        removed=given.removed,
        account=account.outcome,
        free_month_ends_on=account.free_month_ends_on,
        is_free_month_over=account.is_free_month_over,
    )
