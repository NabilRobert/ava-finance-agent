"""The web's routes for categories (D60), passed through to Yosan for the signed-in person.

GET    /api/categories                 the built-ins, their own, and the looks a new one may take
POST   /api/categories                 add one
PATCH  /api/categories/{category_id}   rename, recolour or change its icon
DELETE /api/categories/{category_id}   delete it, its entries moved to `move_to`
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ava.request.request_fields import CategoryChangeFields, NewCategoryFields
from ava_client import owned_body
from web.sessions import Change, Person
from web.state import forwarded, web_state

router = APIRouter()
BusinessId = Annotated[uuid.UUID | None, Query()]
# A category's body is flat (request_fields.py): text and flags. These are the values
# ava_client's owned_body takes and returns (its FieldValue).
type FlatBody = dict[str, str | int | float | bool | None]


def _business(business_id: uuid.UUID | None) -> str | None:
    return None if business_id is None else str(business_id)


def _body(person_id: str, body: NewCategoryFields | CategoryChangeFields) -> FlatBody:
    fields = body.model_dump(mode="json", exclude={"business_id"}, exclude_none=True)
    return owned_body(person_id, _business(body.business_id), **fields)


@router.get("/api/categories")
async def read_categories(
    request: Request, person: Person, business_id: BusinessId = None
) -> JSONResponse:
    params = owned_body(person.user_id, _business(business_id))
    return forwarded(await web_state(request).ava.call("GET", "/v1/categories", params=params))


@router.post("/api/categories")
async def add_category(request: Request, person: Change, body: NewCategoryFields) -> JSONResponse:
    ava_body = _body(person.user_id, body)
    return forwarded(await web_state(request).ava.call("POST", "/v1/categories", body=ava_body))


@router.patch("/api/categories/{category_id}")
async def change_category(
    request: Request, person: Change, category_id: uuid.UUID, body: CategoryChangeFields
) -> JSONResponse:
    path = f"/v1/categories/{category_id}"
    return forwarded(
        await web_state(request).ava.call("PATCH", path, body=_body(person.user_id, body))
    )


@router.delete("/api/categories/{category_id}")
async def delete_category(
    request: Request,
    person: Change,
    category_id: uuid.UUID,
    move_to: Annotated[str, Query(min_length=1, max_length=40)],
    business_id: BusinessId = None,
) -> JSONResponse:
    params = {**owned_body(person.user_id, _business(business_id)), "move_to": move_to}
    path = f"/v1/categories/{category_id}"
    return forwarded(await web_state(request).ava.call("DELETE", path, params=params))
