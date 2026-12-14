"""A person's own asset kinds over the API (D61), for Account's list, the pickers and the bot.

GET    /v1/people/{user_id}/holdings/kinds            the fixed kinds by side, the person's
                                                      own, and the colours and icons a new
                                                      one may take
POST   /v1/people/{user_id}/holdings/kinds            add one (201; its name is capitalised)
PATCH  /v1/people/{user_id}/holdings/kinds/{kind_id}  rename, recolour or change its icon
DELETE /v1/people/{user_id}/holdings/kinds/{kind_id}  delete it, moving its holdings to
                                                      `move_to` (a fixed kind or a kind id)

Behind the caller key and the people gates, like the other holding routes, and only with
assets switched on (`assets_off`). Another person's or an unknown kind is a 404; a value
Yosan won't keep is a 422 naming it (`{"detail": reason}`), and the 21st kind a 409. The
work is src/ava/custom_holding_kinds.py. Included before the holding routes, so "kinds" is
never read as a holding id.
"""

import uuid
from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api_shared import CallerKey, refusal_of, refused_read, state_of
from ava.custom_categories import COLOURS
from ava.custom_holding_kinds import (
    KIND_ICONS,
    MAX_CUSTOM_KINDS,
    KindChanges,
    NewKind,
    NoSuchKindError,
    add_kind,
    change_kind,
    count_holdings_of,
    delete_kind,
    kind_json,
    list_kinds,
)
from ava.gates import Admission, RefusedError
from ava.holding_fields import MAX_MOVE_TO_CHARS, KindChangeFields, NewKindFields
from ava.holding_kind_names import fixed_kinds_for
from ava.holding_problems import ChangeProblemError
from ava.metadata.vocabulary import Feature, HoldingSide, RefusalReason
from ava.worth_store import is_switched_on

router = APIRouter()
CREATED = 201
NOT_FOUND = 404
CONFLICT = 409
UNPROCESSABLE = 422
NO_SUCH_KIND = "no such asset kind of this person's"
KINDS = "/v1/people/{user_id}/holdings/kinds"
KIND = f"{KINDS}/{{kind_id}}"

# One piece of work on the person's kinds, inside the gated transaction.
Work = Callable[[AsyncConnection], Awaitable[dict[str, Any]]]


@contextmanager
def _problems_as_http() -> Generator[None]:
    """A value Yosan won't keep is a 422 (the 21st kind a 409); another person's id a 404."""
    try:
        yield
    except ChangeProblemError as problem:
        status = CONFLICT if problem.reason == "too_many_kinds" else UNPROCESSABLE
        raise HTTPException(status_code=status, detail=problem.reason) from None
    except NoSuchKindError:
        raise HTTPException(status_code=NOT_FOUND, detail=NO_SUCH_KIND) from None


async def _gated(
    request: Request, user_id: uuid.UUID, caller_key: str | None, work: Work, status: int = 200
) -> JSONResponse:
    """The people gates and the assets switch, then the work; raising rolls it back."""
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, Admission(caller_key, None, user_id, None))
        if refusal is not None:
            return refusal
        if not await is_switched_on(connection, user_id, Feature.ASSETS):
            return refused_read(RefusedError(RefusalReason.ASSETS_OFF))
        with _problems_as_http():
            return JSONResponse(await work(connection), status_code=status)


@router.get(KINDS)
async def read_kinds(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> JSONResponse:
    async def work(connection: AsyncConnection) -> dict[str, Any]:
        fixed = {side.value: [kind.value for kind in fixed_kinds_for(side)] for side in HoldingSide}
        return {
            "fixed": fixed,
            "custom": await list_kinds(connection, user_id),
            "colours": list(COLOURS),
            "icons": list(KIND_ICONS),
            "max_custom": MAX_CUSTOM_KINDS,
        }

    return await _gated(request, user_id, caller_key, work)


@router.post(KINDS)
async def add(
    request: Request, user_id: uuid.UUID, body: NewKindFields, caller_key: CallerKey = None
) -> JSONResponse:
    new = NewKind(body.name, body.side, body.colour, body.icon)

    async def work(connection: AsyncConnection) -> dict[str, Any]:
        return {"kind": kind_json(await add_kind(connection, user_id, new))}

    return await _gated(request, user_id, caller_key, work, CREATED)


@router.patch(KIND)
async def change(
    request: Request,
    user_id: uuid.UUID,
    kind_id: uuid.UUID,
    body: KindChangeFields,
    caller_key: CallerKey = None,
) -> JSONResponse:
    changes = KindChanges(body.name, body.colour, body.icon)

    async def work(connection: AsyncConnection) -> dict[str, Any]:
        changed = await change_kind(connection, user_id, kind_id, changes)
        return {"kind": kind_json(changed, await count_holdings_of(connection, user_id, kind_id))}

    return await _gated(request, user_id, caller_key, work)


@router.delete(KIND)
async def remove(
    request: Request,
    user_id: uuid.UUID,
    kind_id: uuid.UUID,
    move_to: Annotated[str, Query(min_length=1, max_length=MAX_MOVE_TO_CHARS)],
    caller_key: CallerKey = None,
) -> JSONResponse:
    async def work(connection: AsyncConnection) -> dict[str, Any]:
        return {"moved": await delete_kind(connection, user_id, kind_id, move_to)}

    return await _gated(request, user_id, caller_key, work)
