"""A person's own asset kinds over the API (D61), for Account's list, the pickers and the bot.

GET    /v1/people/{user_id}/holdings/kinds            the fixed kinds by side, the person's
                                                      own, and the colours and icons a new
                                                      one may take
POST   /v1/people/{user_id}/holdings/kinds            add one (201; its name is capitalised)
PATCH  /v1/people/{user_id}/holdings/kinds/{kind_id}  rename, recolour, change its icon or
                                                      whether it is liquid (D95)
DELETE /v1/people/{user_id}/holdings/kinds/{kind_id}  delete it, moving its holdings to
                                                      `move_to` (a fixed kind or a kind id)
PUT    /v1/people/{user_id}/holdings/kinds/fixed/{kind}
                                                      whether an owned fixed kind counts as
                                                      liquid for them (D103)

Behind the caller key and the people gates, like the other holding routes, and only with
assets switched on (`assets_off`). Another person's or an unknown kind is a 404; a value
Yosan won't keep is `{"detail": reason}`, a 409 for a name taken or fixed or the 21st kind
and a 422 for the rest, the same as a category's; api/problems.py answers both. The work
is src/ava/holdings/custom_holding_kinds.py. Included before the holding routes, so "kinds" is never
read as a holding id.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.holding_models import (
    CustomKindResponse,
    FixedKindLiquidityResponse,
    HoldingKindsResponse,
    KindResponse,
    KindsMovedResponse,
)
from ava.api.shared import CallerKey, plans_start_of, refusal_of, refused_read, state_of
from ava.holdings.custom_holding_kinds import (
    KIND_ICONS,
    MAX_CUSTOM_KINDS,
    KindChanges,
    NewKind,
    add_kind,
    change_kind,
    count_holdings_of,
    delete_kind,
    list_kinds,
)
from ava.holdings.fields import (
    MAX_MOVE_TO_CHARS,
    KindChangeFields,
    KindLiquidityFields,
    NewKindFields,
)
from ava.holdings.kind_liquidity import choose_kind_liquidity, fixed_kind_answers
from ava.holdings.kind_names import fixed_kinds_for
from ava.holdings.worth import LIQUID_KIND_NAMES
from ava.holdings.worth_store import is_switched_on
from ava.lists.own_lists import COLOURS
from ava.metadata.vocabulary import Feature, HoldingKind, HoldingSide, RefusalReason
from ava.request.gates import Admission, RefusedError, Use

router = APIRouter()
CREATED = 201
KINDS = "/v1/people/{user_id}/holdings/kinds"
KIND = f"{KINDS}/{{kind_id}}"
FIXED_KIND = f"{KINDS}/fixed/{{kind}}"

# One piece of work on the person's kinds, inside the gated transaction, and its answer.
Work = Callable[[AsyncConnection], Awaitable[BaseModel]]


def _admission(user_id: uuid.UUID, caller_key: str | None) -> Admission:
    return Admission(caller_key, None, user_id, None)


async def _gated(
    request: Request, admission: Admission, work: Work, *, use: Use, status: int = 200
) -> JSONResponse:
    """The people gates and the assets switch, then the work; raising rolls it back. `use`:
    a new kind records, so a Freeze stops it (D102); renaming or deleting one corrects."""
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission, use, starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        if not await is_switched_on(connection, admission.user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        answer = await work(connection)
        return JSONResponse(answer.model_dump(mode="json"), status_code=status)


@router.get(KINDS, response_model=HoldingKindsResponse)
async def read_kinds(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> JSONResponse:
    async def work(connection: AsyncConnection) -> HoldingKindsResponse:
        counted = await list_kinds(connection, user_id)
        return HoldingKindsResponse(
            fixed={side: list(fixed_kinds_for(side)) for side in HoldingSide},
            fixed_liquid=await fixed_kind_answers(connection, user_id),
            custom=[CustomKindResponse.of_counted(kind) for kind in counted],
            liquid_names=sorted(LIQUID_KIND_NAMES),
            colours=list(COLOURS),
            icons=list(KIND_ICONS),
            max_custom=MAX_CUSTOM_KINDS,
        )

    return await _gated(request, _admission(user_id, caller_key), work, use="read")


@router.post(KINDS, response_model=KindResponse, status_code=CREATED)
async def add(
    request: Request, user_id: uuid.UUID, body: NewKindFields, caller_key: CallerKey = None
) -> JSONResponse:
    new = NewKind(body.name, body.side, body.colour, body.icon, body.is_liquid)

    async def work(connection: AsyncConnection) -> KindResponse:
        return KindResponse(
            kind=CustomKindResponse.counted(await add_kind(connection, user_id, new))
        )

    return await _gated(
        request, _admission(user_id, caller_key), work, use="record", status=CREATED
    )


@router.patch(KIND, response_model=KindResponse)
async def change(
    request: Request,
    user_id: uuid.UUID,
    kind_id: uuid.UUID,
    body: KindChangeFields,
    caller_key: CallerKey = None,
) -> JSONResponse:
    changes = KindChanges(body.name, body.colour, body.icon, body.is_liquid)

    async def work(connection: AsyncConnection) -> KindResponse:
        changed = await change_kind(connection, user_id, kind_id, changes)
        holding_count = await count_holdings_of(connection, user_id, kind_id)
        return KindResponse(kind=CustomKindResponse.counted(changed, holding_count))

    return await _gated(request, _admission(user_id, caller_key), work, use="correct")


@router.delete(KIND, response_model=KindsMovedResponse)
async def remove(
    request: Request,
    user_id: uuid.UUID,
    kind_id: uuid.UUID,
    move_to: Annotated[str, Query(min_length=1, max_length=MAX_MOVE_TO_CHARS)],
    caller_key: CallerKey = None,
) -> JSONResponse:
    async def work(connection: AsyncConnection) -> KindsMovedResponse:
        return KindsMovedResponse(moved=await delete_kind(connection, user_id, kind_id, move_to))

    return await _gated(request, _admission(user_id, caller_key), work, use="correct")


@router.put(FIXED_KIND, response_model=FixedKindLiquidityResponse)
async def choose_liquidity(
    request: Request,
    user_id: uuid.UUID,
    kind: HoldingKind,
    body: KindLiquidityFields,
    caller_key: CallerKey = None,
) -> JSONResponse:
    """A setting, like a kind's switch, so a Freeze leaves it open (D102)."""

    async def work(connection: AsyncConnection) -> FixedKindLiquidityResponse:
        await choose_kind_liquidity(connection, user_id, kind, body.is_liquid, datetime.now(UTC))
        return FixedKindLiquidityResponse(kind=kind, is_liquid=body.is_liquid)

    return await _gated(request, _admission(user_id, caller_key), work, use="correct")
