"""The web's Assets page (slice A3), passed through to Yosan for the signed-in person.

GET    /api/assets                                  switched on? when, and where it was chosen
GET    /api/assets/notice?language=id               the notice to show before switching on
POST   /api/assets                                  switch on or off (recorded as the web's)
GET    /api/assets/worth                            the total and its lines
GET    /api/assets/history                          the totals at each month end, plus today
GET    /api/assets/holdings/{id}                    one holding and its dated rows
POST   /api/assets/holdings                         add one
PATCH  /api/assets/holdings/{id}                    change its details
POST   /api/assets/holdings/{id}/amounts            a new dated amount
PATCH  /api/assets/holdings/{id}/amounts/{row}      fix a mistyped row
DELETE /api/assets/holdings/{id}/amounts/{row}      delete a row
POST   /api/assets/holdings/{id}/close              sold or paid off
GET    /api/assets/kinds                            the fixed kinds and the person's own (D61)
POST   /api/assets/kinds                            add one of their own
PATCH  /api/assets/kinds/{id}                       rename, recolour or change its icon
DELETE /api/assets/kinds/{id}?move_to=              delete it, moving its holdings
PUT    /api/assets/kinds/fixed/{kind}               whether a fixed kind is liquid (D103)
GET    /api/assets/deletion                         what deleting takes, and any deadline
POST   /api/assets/deletion                         switch off and delete after the grace
DELETE /api/assets/deletion                         undo it

The browser never names a person: the id comes from the session, and a write needs the
change header (`Change`). Yosan's status and body come back as they are (`forwarded`).
A browser may send its own Idempotency-Key when adding, so a double click saves once.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ava.agreement import Language
from ava.api.shared import IdempotencyHeader
from ava.holdings.fields import (
    MAX_MOVE_TO_CHARS,
    AmountFixFields,
    AssetsChoiceFields,
    CloseFields,
    HoldingChangeFields,
    KindChangeFields,
    KindLiquidityFields,
    NewAmountFields,
    NewHoldingFields,
    NewKindFields,
)
from ava.metadata.vocabulary import HoldingKind
from web.routes.entries import WEB_CHANNEL
from web.sessions import Change, Person, SignedIn
from web.state import forwarded, web_state

router = APIRouter()


def _people_path(person: SignedIn, rest: str = "") -> str:
    return f"/v1/people/{person.user_id}{rest}"


def _holding_path(person: SignedIn, holding_id: uuid.UUID, rest: str = "") -> str:
    return _people_path(person, f"/holdings/{holding_id}{rest}")


def _sent(body: BaseModel) -> dict[str, object]:
    """Only the fields the browser sent: a null clears an optional one, a missing one stays."""
    return body.model_dump(mode="json", exclude_unset=True)


def _idempotency(key: str | None) -> dict[str, str] | None:
    return None if key is None else {"Idempotency-Key": key}


async def _passed(
    request: Request,
    method: str,
    path: str,
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    ava = web_state(request).ava
    return forwarded(await ava.call(method, path, body=body, extra_headers=headers))


@router.get("/api/assets")
async def read_choice(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _people_path(person, "/assets"))


@router.get("/api/assets/notice")
async def read_notice(
    request: Request, _person: Person, language: Annotated[Language, Query()] = "id"
) -> JSONResponse:
    ava = web_state(request).ava
    response = await ava.call("GET", "/v1/assets/notice", params={"language": language})
    return forwarded(response)


@router.post("/api/assets")
async def choose(request: Request, person: Change, body: AssetsChoiceFields) -> JSONResponse:
    choice = {**_sent(body), "channel": WEB_CHANNEL}
    return await _passed(request, "POST", _people_path(person, "/assets"), choice)


@router.get("/api/assets/worth")
async def read_worth(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _people_path(person, "/worth"))


@router.get("/api/assets/history")
async def read_history(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _people_path(person, "/worth/history"))


@router.get("/api/assets/holdings/{holding_id}")
async def read_holding(request: Request, person: Person, holding_id: uuid.UUID) -> JSONResponse:
    return await _passed(request, "GET", _holding_path(person, holding_id))


@router.post("/api/assets/holdings")
async def add_holding(
    request: Request,
    person: Change,
    body: NewHoldingFields,
    idempotency_key: IdempotencyHeader = None,
) -> JSONResponse:
    path = _people_path(person, "/holdings")
    return await _passed(request, "POST", path, _sent(body), _idempotency(idempotency_key))


@router.patch("/api/assets/holdings/{holding_id}")
async def change_holding(
    request: Request, person: Change, holding_id: uuid.UUID, body: HoldingChangeFields
) -> JSONResponse:
    return await _passed(request, "PATCH", _holding_path(person, holding_id), _sent(body))


@router.post("/api/assets/holdings/{holding_id}/amounts")
async def add_amount(
    request: Request,
    person: Change,
    holding_id: uuid.UUID,
    body: NewAmountFields,
    idempotency_key: IdempotencyHeader = None,
) -> JSONResponse:
    path = _holding_path(person, holding_id, "/amounts")
    return await _passed(request, "POST", path, _sent(body), _idempotency(idempotency_key))


@router.patch("/api/assets/holdings/{holding_id}/amounts/{amount_id}")
async def fix_amount(
    request: Request,
    person: Change,
    holding_id: uuid.UUID,
    amount_id: uuid.UUID,
    body: AmountFixFields,
) -> JSONResponse:
    path = _holding_path(person, holding_id, f"/amounts/{amount_id}")
    return await _passed(request, "PATCH", path, _sent(body))


@router.delete("/api/assets/holdings/{holding_id}/amounts/{amount_id}")
async def delete_amount(
    request: Request, person: Change, holding_id: uuid.UUID, amount_id: uuid.UUID
) -> JSONResponse:
    path = _holding_path(person, holding_id, f"/amounts/{amount_id}")
    return await _passed(request, "DELETE", path)


@router.post("/api/assets/holdings/{holding_id}/close")
async def close_holding(
    request: Request, person: Change, holding_id: uuid.UUID, body: CloseFields
) -> JSONResponse:
    path = _holding_path(person, holding_id, "/close")
    return await _passed(request, "POST", path, _sent(body))


@router.get("/api/assets/kinds")
async def read_kinds(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _people_path(person, "/holdings/kinds"))


@router.post("/api/assets/kinds")
async def add_kind(request: Request, person: Change, body: NewKindFields) -> JSONResponse:
    return await _passed(request, "POST", _people_path(person, "/holdings/kinds"), _sent(body))


@router.patch("/api/assets/kinds/{kind_id}")
async def change_kind(
    request: Request, person: Change, kind_id: uuid.UUID, body: KindChangeFields
) -> JSONResponse:
    path = _people_path(person, f"/holdings/kinds/{kind_id}")
    return await _passed(request, "PATCH", path, _sent(body))


@router.delete("/api/assets/kinds/{kind_id}")
async def delete_kind(
    request: Request,
    person: Change,
    kind_id: uuid.UUID,
    move_to: Annotated[str, Query(min_length=1, max_length=MAX_MOVE_TO_CHARS)],
) -> JSONResponse:
    ava = web_state(request).ava
    path = _people_path(person, f"/holdings/kinds/{kind_id}")
    return forwarded(await ava.call("DELETE", path, params={"move_to": move_to}))


@router.put("/api/assets/kinds/fixed/{kind}")
async def choose_kind_liquidity(
    request: Request, person: Change, kind: HoldingKind, body: KindLiquidityFields
) -> JSONResponse:
    path = _people_path(person, f"/holdings/kinds/fixed/{kind.value}")
    return await _passed(request, "PUT", path, _sent(body))


@router.get("/api/assets/deletion")
async def read_deletion(request: Request, person: Person) -> JSONResponse:
    return await _passed(request, "GET", _people_path(person, "/holdings/deletion"))


@router.post("/api/assets/deletion")
async def ask_deletion(request: Request, person: Change) -> JSONResponse:
    path = _people_path(person, "/holdings/deletion")
    return await _passed(request, "POST", path, {"channel": WEB_CHANNEL})


@router.delete("/api/assets/deletion")
async def undo_deletion(request: Request, person: Change) -> JSONResponse:
    return await _passed(request, "DELETE", _people_path(person, "/holdings/deletion"))
