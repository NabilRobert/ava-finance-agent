"""Yosan's routes for categories (D60): the built-ins and the owner's own.

GET    /v1/categories                 the built-ins, the owner's own, and the colours and
                                      icons a new one may take
POST   /v1/categories                 add one (its name is capitalised)
PATCH  /v1/categories/{category_id}   rename, recolour or change its icon; entries follow a rename
DELETE /v1/categories/{category_id}   delete it, moving its entries to `move_to`

Behind the caller key and the gates any read runs: a person's own, or a business's for its
approved members, like its entries. The work is src/ava/custom_categories.py.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from ava.api_receipts import Whose
from ava.api_shared import CallerKey, refusal_of, state_of
from ava.content.category_tables import MAX_CATEGORY_NAME_CHARS
from ava.custom_categories import (
    COLOURS,
    ICONS,
    MAX_CUSTOM_CATEGORIES,
    CategoryChanges,
    CategoryProblemError,
    NewCategory,
    add_category,
    built_in_for,
    change_category,
    delete_category,
    list_custom,
)
from ava.gates import Admission
from ava.metadata.vocabulary import EntryDirection
from ava.owners import owner_of

CATEGORY_PROBLEM_STATUS = {
    "no_such_category": 404,
    "name_taken": 409,
    "too_many_categories": 409,
    "built_in_name": 409,
    "bad_name": 422,
    "bad_look": 422,
    "bad_move_to": 422,
}

router = APIRouter()
Name = Annotated[str, Field(min_length=1, max_length=MAX_CATEGORY_NAME_CHARS)]


class NewCategoryBody(Whose):
    name: Name
    direction: EntryDirection
    colour: str
    icon: str


class CategoryChangeBody(Whose):
    name: Name | None = None
    colour: str | None = None
    icon: str | None = None


def _problem(problem: CategoryProblemError) -> JSONResponse:
    return JSONResponse(
        {"status": problem.reason}, status_code=CATEGORY_PROBLEM_STATUS[problem.reason]
    )


@router.get("/v1/categories", response_model=None)
async def read_categories(
    request: Request, whose: Annotated[Whose, Query()], caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        custom = await list_custom(connection, owner_of(admission))
    return {
        "built_in": {
            direction.value: list(built_in_for(direction)) for direction in EntryDirection
        },
        "custom": custom,
        "colours": list(COLOURS),
        "icons": list(ICONS),
        "max_custom": MAX_CUSTOM_CATEGORIES,
    }


@router.post("/v1/categories", response_model=None)
async def add(
    request: Request, body: NewCategoryBody, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    new = NewCategory(body.name, body.direction, body.colour, body.icon)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            return {
                "status": "added",
                "category": await add_category(connection, owner_of(admission), new),
            }
        except CategoryProblemError as problem:
            return _problem(problem)


@router.patch("/v1/categories/{category_id}", response_model=None)
async def change(
    request: Request, category_id: uuid.UUID, body: CategoryChangeBody, caller_key: CallerKey = None
) -> dict[str, Any] | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    changes = CategoryChanges(body.name, body.colour, body.icon)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            changed = await change_category(connection, owner_of(admission), category_id, changes)
        except CategoryProblemError as problem:
            return _problem(problem)
    return {"status": "changed", "category": changed}


@router.delete("/v1/categories/{category_id}", response_model=None)
async def remove(
    request: Request,
    category_id: uuid.UUID,
    whose: Annotated[Whose, Query()],
    move_to: Annotated[str, Query(min_length=1, max_length=MAX_CATEGORY_NAME_CHARS)],
    caller_key: CallerKey = None,
) -> dict[str, Any] | JSONResponse:
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission)
        if refusal is not None:
            return refusal
        try:
            moved = await delete_category(connection, owner_of(admission), category_id, move_to)
        except CategoryProblemError as problem:
            return _problem(problem)
    return {"status": "deleted", "moved": moved}
