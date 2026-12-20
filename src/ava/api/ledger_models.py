"""The ledger's answers as JSON shapes: categories, saved entries, fixes, totals, receipts and
the admin's activity page. Each route sets one as its `response_model`, so the API documents
it and a field is named once.

The work that builds an answer (src/ava/entries/, src/ava/activity/) returns these models
too, so the shape isn't written twice. This module imports nothing from FastAPI or the
routes, which keeps that import one-way. The bot and the web read the same shapes as
TypedDicts in src/ava_client/.
"""

import uuid
from typing import Literal

from pydantic import BaseModel

from ava.metadata.vocabulary import EntryDirection


class CustomCategoryResponse(BaseModel):
    """One of the owner's own categories (D60), as the pickers draw it."""

    category_id: uuid.UUID
    name: str
    direction: EntryDirection
    colour: str  # one of own_lists.COLOURS
    icon: str  # one of entries/custom_categories.ICONS


class CategoriesResponse(BaseModel):
    """Every category an entry may go in, and the looks a new one may take."""

    built_in: dict[EntryDirection, list[str]]  # the fixed list (D31), per direction
    custom: list[CustomCategoryResponse]
    colours: list[str]
    icons: list[str]
    max_custom: int  # how many of their own an owner may have


class CategoryAddedResponse(BaseModel):
    """A new category, its name capitalised and its look picked if none was given."""

    status: Literal["added"] = "added"
    category: CustomCategoryResponse


class CategoryChangedResponse(BaseModel):
    """The category after a rename, recolour or new icon."""

    status: Literal["changed"] = "changed"
    category: CustomCategoryResponse


class CategoryDeletedResponse(BaseModel):
    """The category is gone; `moved` entries now sit under the category the caller named."""

    status: Literal["deleted"] = "deleted"
    moved: int
