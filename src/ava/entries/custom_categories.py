"""People's own categories (D60): made, renamed, recoloured and deleted, beside the
built-in list (D31), which never changes.

- `tidy_name` capitalises each word and tidies spaces, so "kopi  susu" and "Kopi Susu"
  are one category; names are compared ignoring case, and a built-in's name can't be taken.
- Renaming or deleting moves everything filed under the old name (entries, drafts and the
  words Yosan was taught) in the same transaction, so no entry is left under a name that no
  longer exists. Deleting asks where they go; the caller passes it.
- Colours and icons come from the sets the web draws with (`own_lists.COLOURS`, `ICONS`);
  the web reads them from GET /v1/categories, so the two can't drift. The name and look
  rules are the asset kinds' too (src/ava/lists/own_lists.py).

The caller scopes the connection to the owner (row-level security); every query also
filters by the owner.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import ColumnElement, Row, Table, delete, func, literal, select, true, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.ledger_models import CustomCategoryResponse
from ava.content.category_tables import MAX_CATEGORY_NAME_CHARS, custom_categories
from ava.content.tables import category_words, entry_drafts, ledger_entries
from ava.lists.category_names import tidy_name
from ava.lists.change_problems import ChangeProblemError
from ava.lists.own_lists import COLOURS, check_look, check_name, take_turn
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind
from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES

MAX_CUSTOM_CATEGORIES: Final = 20  # per owner (D60)
LIST_NAME: Final = "custom_categories"  # whose turn it is (own_lists.take_turn)
# Lucide icon names the web can draw for a custom category (web/src/lib/customCategories.ts).
DEFAULT_ICON: Final = "tag"
ICONS: Final = (
    "tag", "coffee", "car", "house", "gift", "book", "plane", "shirt", "dumbbell", "paw-print",
    "baby", "gamepad", "music", "graduation-cap", "wrench", "smartphone", "heart", "star",
)  # fmt: skip
BUILT_IN: Final = frozenset(name.casefold() for name in (*SPENDING_CATEGORIES, *INCOME_CATEGORIES))


class NoSuchCategoryError(Exception):
    """No such category of this owner's: the caller answers 404."""


@dataclass(frozen=True)
class CategoryChanges:
    """What a change sets; None leaves it as it is."""

    name: str | None = None
    colour: str | None = None
    icon: str | None = None


@dataclass(frozen=True)
class NewCategory:
    name: str
    direction: EntryDirection
    colour: str | None = None  # None: the next colour in turn
    icon: str | None = None  # None: the tag


def _owned(owner: Owner) -> list[ColumnElement[bool]]:
    return [
        custom_categories.c.owner_kind == owner.kind,
        custom_categories.c.owner_id == owner.owner_id,
    ]


async def custom_names(
    connection: AsyncConnection, owner: Owner, direction: EntryDirection
) -> tuple[str, ...]:
    """The owner's own categories for this direction, A to Z."""
    rows = await connection.scalars(
        select(custom_categories.c.name)
        .where(*_owned(owner), custom_categories.c.direction == direction)
        .order_by(func.lower(custom_categories.c.name))
    )
    return tuple(rows.all())


def built_in_for(direction: EntryDirection) -> tuple[str, ...]:
    return INCOME_CATEGORIES if direction == EntryDirection.INCOME else SPENDING_CATEGORIES


async def choices_for(
    connection: AsyncConnection, owner: Owner, direction: EntryDirection
) -> tuple[str, ...]:
    """Every category an entry of this direction may go in: the built-ins, the owner's own,
    then the built-in catch-all (Lainnya, Pemasukan Lain) last. Last matters: the model's
    guess falls back to the last choice (categoriser.py), and pickers end with it."""
    *named, catch_all = built_in_for(direction)
    return (*named, *await custom_names(connection, owner, direction), catch_all)


async def list_custom(connection: AsyncConnection, owner: Owner) -> list[CustomCategoryResponse]:
    rows = await connection.execute(
        select(custom_categories)
        .where(*_owned(owner))
        .order_by(func.lower(custom_categories.c.name))
    )
    return [_category_of(row) for row in rows.all()]


def _category_of(row: Row[tuple[object, ...]]) -> CustomCategoryResponse:
    """A row of `custom_categories` as the API shows it."""
    return CustomCategoryResponse.model_validate(row, from_attributes=True)


async def _check_name(
    connection: AsyncConnection, owner: Owner, name: str, renaming: uuid.UUID | None = None
) -> None:
    """`renaming`: the category being renamed, which never takes its own name."""
    check_name(name, MAX_CATEGORY_NAME_CHARS, BUILT_IN)
    # Postgres lowers both sides, as the unique index on lower(name) does: Python lowers
    # some letters ("İ") differently, and a miss here hits the index as an error.
    taken = await connection.scalar(
        select(func.count())
        .select_from(custom_categories)
        .where(
            *_owned(owner),
            func.lower(custom_categories.c.name) == func.lower(literal(name)),
            custom_categories.c.category_id != renaming if renaming else true(),
        )
    )
    if taken:
        raise ChangeProblemError("name_taken")


async def add_category(
    connection: AsyncConnection, owner: Owner, new: NewCategory
) -> CustomCategoryResponse:
    name = tidy_name(new.name)
    await take_turn(connection, LIST_NAME, owner.owner_id)
    await _check_name(connection, owner, name)
    count = (
        await connection.scalar(
            select(func.count()).select_from(custom_categories).where(*_owned(owner))
        )
        or 0
    )
    if count >= MAX_CUSTOM_CATEGORIES:
        raise ChangeProblemError("too_many")
    # Made in a hurry (the bot, a picker): the next colour in turn and the tag icon.
    colour, icon = new.colour or COLOURS[count % len(COLOURS)], new.icon or DEFAULT_ICON
    check_look(colour, icon, ICONS)
    category_id = uuid.uuid4()
    await connection.execute(
        custom_categories.insert().values(
            category_id=category_id,
            owner_kind=owner.kind,
            owner_id=owner.owner_id,
            name=name,
            direction=new.direction,
            colour=colour,
            icon=icon,
            created_at=datetime.now(UTC),
        )
    )
    return CustomCategoryResponse(
        category_id=category_id, name=name, direction=new.direction, colour=colour, icon=icon
    )


async def _owned_row(
    connection: AsyncConnection, owner: Owner, category_id: uuid.UUID
) -> CustomCategoryResponse:
    """The owner's category, locked until the transaction ends."""
    row = (
        await connection.execute(
            select(custom_categories)
            .where(*_owned(owner), custom_categories.c.category_id == category_id)
            .with_for_update()
        )
    ).first()
    if row is None:
        raise NoSuchCategoryError
    return _category_of(row)


def _filed_by(table: Table, owner: Owner) -> list[ColumnElement[bool]]:
    """Rows of the owner in a table that files by owner kind and id, or by user and business."""
    if "owner_kind" in table.c:
        return [table.c.owner_kind == owner.kind, table.c.owner_id == owner.owner_id]
    if owner.kind == OwnerKind.BUSINESS:
        return [table.c.business_id == owner.owner_id]
    return [table.c.user_id == owner.owner_id, table.c.business_id.is_(None)]


async def _move_filed(connection: AsyncConnection, owner: Owner, old: str, new: str) -> int:
    """Everything filed under `old` goes under `new`: entries, drafts and taught words."""
    moved = await connection.execute(
        update(ledger_entries)
        .where(*_filed_by(ledger_entries, owner), ledger_entries.c.category == old)
        .values(category=new)
    )
    await connection.execute(
        update(entry_drafts)
        .where(*_filed_by(entry_drafts, owner), entry_drafts.c.category == old)
        .values(category=new)
    )
    await connection.execute(
        update(category_words)
        .where(*_filed_by(category_words, owner), category_words.c.category == old)
        .values(category=new, updated_at=datetime.now(UTC))
    )
    return moved.rowcount


async def change_category(
    connection: AsyncConnection,
    owner: Owner,
    category_id: uuid.UUID,
    changes: CategoryChanges,
) -> CustomCategoryResponse:
    """A new name (what was filed under the old one follows it), colour or icon."""
    await take_turn(connection, LIST_NAME, owner.owner_id)
    row = await _owned_row(connection, owner, category_id)
    name = tidy_name(changes.name or row.name)
    if name.lower() != row.name.lower():
        await _check_name(connection, owner, name, renaming=category_id)
    colour, icon = changes.colour or row.colour, changes.icon or row.icon
    check_look(colour, icon, ICONS)
    await connection.execute(
        update(custom_categories)
        .where(custom_categories.c.category_id == category_id)
        .values(name=name, colour=colour, icon=icon)
    )
    if name != row.name:
        await _move_filed(connection, owner, row.name, name)
    return CustomCategoryResponse(
        category_id=category_id, name=name, direction=row.direction, colour=colour, icon=icon
    )


async def delete_category(
    connection: AsyncConnection, owner: Owner, category_id: uuid.UUID, move_to: str
) -> int:
    """Deletes it after moving what was filed under it to `move_to`, a category of the same
    direction; returns how many entries moved."""
    row = await _owned_row(connection, owner, category_id)
    choices = await choices_for(connection, owner, row.direction)
    if move_to == row.name or move_to not in choices:
        raise ChangeProblemError("move_to_not_fitting")
    moved = await _move_filed(connection, owner, row.name, move_to)
    await connection.execute(
        delete(custom_categories).where(custom_categories.c.category_id == category_id)
    )
    return moved
