"""Yosan's routes for categories (D60): the built-ins and the owner's own.

GET    /v1/categories                 the built-ins, the owner's own, and the colours and
                                      icons a new one may take
POST   /v1/categories                 add one (its name is capitalised)
PATCH  /v1/categories/{category_id}   rename, recolour or change its icon; entries follow a rename
DELETE /v1/categories/{category_id}   delete it, moving its entries to `move_to`

Behind the caller key and the gates any read runs: a person's own, or a business's for its
approved members, like its entries. A change Yosan won't keep is answered like a custom
kind's, `{"detail": reason}` (api/problems.py). The work is src/ava/entries/custom_categories.py.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from ava.api.ledger_models import (
    CategoriesResponse,
    CategoryAddedResponse,
    CategoryChangedResponse,
    CategoryDeletedResponse,
)
from ava.api.receipts import Whose
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.content.category_tables import MAX_CATEGORY_NAME_CHARS
from ava.entries.custom_categories import (
    ICONS,
    MAX_CUSTOM_CATEGORIES,
    CategoryChanges,
    NewCategory,
    add_category,
    built_in_for,
    change_category,
    delete_category,
    list_custom,
)
from ava.lists.own_lists import COLOURS
from ava.metadata.vocabulary import EntryDirection
from ava.request.gates import Admission
from ava.request.owners import owner_of
from ava.request.request_fields import CategoryChangeFields, NewCategoryFields

router = APIRouter()


class NewCategoryBody(NewCategoryFields):
    user_id: uuid.UUID


class CategoryChangeBody(CategoryChangeFields):
    user_id: uuid.UUID


@router.get("/v1/categories", response_model=CategoriesResponse)
async def read_categories(
    request: Request, whose: Annotated[Whose, Query()], caller_key: CallerKey = None
) -> CategoriesResponse | JSONResponse:
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(connection, admission, "read", starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        custom = await list_custom(connection, owner_of(admission))
    return CategoriesResponse(
        built_in={direction: list(built_in_for(direction)) for direction in EntryDirection},
        custom=custom,
        colours=list(COLOURS),
        icons=list(ICONS),
        max_custom=MAX_CUSTOM_CATEGORIES,
    )


@router.post("/v1/categories", response_model=CategoryAddedResponse)
async def add(
    request: Request, body: NewCategoryBody, caller_key: CallerKey = None
) -> CategoryAddedResponse | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    new = NewCategory(body.name, body.direction, body.colour, body.icon)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "record", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        added = await add_category(connection, owner_of(admission), new)
    return CategoryAddedResponse(category=added)


@router.patch("/v1/categories/{category_id}", response_model=CategoryChangedResponse)
async def change(
    request: Request, category_id: uuid.UUID, body: CategoryChangeBody, caller_key: CallerKey = None
) -> CategoryChangedResponse | JSONResponse:
    admission = Admission(caller_key, None, body.user_id, body.business_id)
    changes = CategoryChanges(body.name, body.colour, body.icon)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        changed = await change_category(connection, owner_of(admission), category_id, changes)
    return CategoryChangedResponse(category=changed)


@router.delete("/v1/categories/{category_id}", response_model=CategoryDeletedResponse)
async def remove(
    request: Request,
    category_id: uuid.UUID,
    whose: Annotated[Whose, Query()],
    move_to: Annotated[str, Query(min_length=1, max_length=MAX_CATEGORY_NAME_CHARS)],
    caller_key: CallerKey = None,
) -> CategoryDeletedResponse | JSONResponse:
    admission = Admission(caller_key, None, whose.user_id, whose.business_id)
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        moved = await delete_category(connection, owner_of(admission), category_id, move_to)
    return CategoryDeletedResponse(moved=moved)
