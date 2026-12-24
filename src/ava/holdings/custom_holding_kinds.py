"""People's own asset kinds (D61): made, renamed, recoloured and deleted, beside the fixed
11 (AS2), which never change.

- Names as in D60 (`tidy_name`): each word capitalised, spaces tidied, compared ignoring
  case; a fixed kind's name in id, en or ja can't be taken (src/ava/holdings/kind_names.py).
- A kind is for owned or owed, and keeps its side: its holdings have that side.
- Deleting moves its holdings, open and closed, in the same transaction: to an unpriced
  fixed kind of its side, or another of the person's kinds of its side. Drafts naming it
  lose it and go back to Other.
- Colours and icons come from the sets the web draws with; the web reads them from GET
  /v1/people/{id}/holdings/kinds, so the two can't drift. The name and look rules are the
  categories' too (src/ava/lists/own_lists.py).

The caller scopes the connection to the person (row-level security); every query also
filters by the person. How a holding takes a kind is in src/ava/holdings/kind_choice.py.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Literal, TypedDict

from sqlalchemy import (
    ColumnElement,
    RowMapping,
    delete,
    func,
    literal,
    select,
    text,
    true,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import MAX_KIND_NAME_CHARS, custom_holding_kinds, holdings
from ava.holdings.kind_names import TAKEN_KIND_NAMES, unpriced_kinds_for
from ava.holdings.worth import is_liquid_kind_name
from ava.lists.category_names import tidy_name
from ava.lists.change_problems import ChangeProblemError
from ava.lists.own_lists import COLOURS, check_look, check_name, take_turn
from ava.metadata.vocabulary import HoldingKind, HoldingSide

MAX_CUSTOM_KINDS: Final = 20  # per person (D61)
LIST_NAME: Final = "custom_holding_kinds"  # whose turn it is (own_lists.take_turn)
DEFAULT_KIND_ICON: Final = "tag"
# Lucide icon names the web can draw for a custom kind, chosen for things people own or owe.
KIND_ICONS: Final = (
    "tag", "trending-up", "bitcoin", "landmark", "piggy-bank", "briefcase", "building",
    "wallet", "chart-pie", "gem", "car", "house", "credit-card", "hand-coins",
    "graduation-cap", "heart",
)  # fmt: skip


# How owned_kind locks the kind: FOR UPDATE, FOR KEY SHARE, or not at all.
type KindLock = Literal["update", "link"] | None


class NoSuchKindError(Exception):
    """No such kind of this person's: the caller answers 404."""


@dataclass(frozen=True)
class NewKind:
    name: str
    side: HoldingSide
    colour: str | None = None  # None: the next colour in turn
    icon: str | None = None  # None: the tag
    # None: the name decides (is_liquid_kind_name, D108). Ignored for an owed kind: a debt
    # is never liquid (D95).
    is_liquid: bool | None = None


@dataclass(frozen=True)
class KindChanges:
    """What a change sets; None leaves it as it is. The side never changes."""

    name: str | None = None
    colour: str | None = None
    icon: str | None = None
    is_liquid: bool | None = None


@dataclass(frozen=True)
class CustomKind:
    """One of a person's own kinds: a row of custom_holding_kinds."""

    kind_id: uuid.UUID
    name: str  # as tidy_name left it: each word capitalised
    side: HoldingSide  # its holdings' side, which never changes
    colour: str  # one of own_lists.COLOURS
    icon: str  # one of KIND_ICONS
    is_liquid: bool  # counted as liquid on the Assets page (D95)


@dataclass(frozen=True)
class CountedKind:
    """A kind with how many of the person's holdings, open or closed, are of it."""

    kind: CustomKind
    holding_count: int


class KindMove(TypedDict):
    """What a deleted kind's holdings become (`_move_values`)."""

    kind: HoldingKind
    custom_kind_id: uuid.UUID | None  # None: a fixed kind, so no own kind any more


def _custom_kind(row: RowMapping) -> CustomKind:
    side = HoldingSide(row["side"])
    look = (row["colour"], row["icon"])
    return CustomKind(row["kind_id"], row["name"], side, *look, row["is_liquid"])


def _theirs(user_id: uuid.UUID) -> ColumnElement[bool]:
    return custom_holding_kinds.c.user_id == user_id


async def kind_rows(connection: AsyncConnection, user_id: uuid.UUID) -> list[CustomKind]:
    """The person's own kinds, A to Z."""
    rows = await connection.execute(
        select(custom_holding_kinds)
        .where(_theirs(user_id))
        .order_by(func.lower(custom_holding_kinds.c.name))
    )
    return [_custom_kind(row) for row in rows.mappings()]


async def list_kinds(connection: AsyncConnection, user_id: uuid.UUID) -> list[CountedKind]:
    """Each of the person's kinds, with how many holdings (open or closed) are of it, so
    the web knows whether deleting it must ask where they go."""
    counts = await connection.execute(
        select(holdings.c.custom_kind_id, func.count())
        .where(holdings.c.user_id == user_id, holdings.c.custom_kind_id.is_not(None))
        .group_by(holdings.c.custom_kind_id)
    )
    count_of: dict[uuid.UUID, int] = {kind_id: count for kind_id, count in counts.all()}
    kinds = await kind_rows(connection, user_id)
    return [CountedKind(kind, count_of.get(kind.kind_id, 0)) for kind in kinds]


async def count_holdings_of(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: uuid.UUID
) -> int:
    counted = await connection.scalar(
        select(func.count())
        .select_from(holdings)
        .where(holdings.c.user_id == user_id, holdings.c.custom_kind_id == kind_id)
    )
    return counted or 0


async def _check_name(
    connection: AsyncConnection, user_id: uuid.UUID, name: str, renaming: uuid.UUID | None = None
) -> None:
    """`renaming`: the kind being renamed, which never takes its own name."""
    check_name(name, MAX_KIND_NAME_CHARS, TAKEN_KIND_NAMES)
    # Postgres lowers both sides, as the unique index on lower(name) does: Python lowers
    # some letters ("İ") differently, and a miss here hits the index as an error.
    taken = await connection.scalar(
        select(func.count())
        .select_from(custom_holding_kinds)
        .where(
            _theirs(user_id),
            func.lower(custom_holding_kinds.c.name) == func.lower(literal(name)),
            custom_holding_kinds.c.kind_id != renaming if renaming else true(),
        )
    )
    if taken:
        raise ChangeProblemError("name_taken")


def _starts_liquid(new: NewKind, name: str) -> bool:
    """The person's answer if they gave one, else what the name says (D108); never for owed."""
    if new.side != HoldingSide.OWNED:
        return False
    return is_liquid_kind_name(name) if new.is_liquid is None else new.is_liquid


async def add_kind(connection: AsyncConnection, user_id: uuid.UUID, new: NewKind) -> CustomKind:
    name = tidy_name(new.name)
    await take_turn(connection, LIST_NAME, user_id)
    await _check_name(connection, user_id, name)
    count = (
        await connection.scalar(
            select(func.count()).select_from(custom_holding_kinds).where(_theirs(user_id))
        )
        or 0
    )
    if count >= MAX_CUSTOM_KINDS:
        raise ChangeProblemError("too_many")
    # Made in a hurry (the bot's "+ Jenis baru"): the next colour in turn and the tag.
    colour = new.colour or COLOURS[count % len(COLOURS)]
    icon = new.icon or DEFAULT_KIND_ICON
    check_look(colour, icon, KIND_ICONS)
    added = await connection.execute(
        custom_holding_kinds.insert()
        .values(
            kind_id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            side=new.side,
            colour=colour,
            icon=icon,
            is_liquid=_starts_liquid(new, name),
            created_at=datetime.now(UTC),
        )
        .returning(*custom_holding_kinds.c)
    )
    return _custom_kind(added.mappings().one())


async def owned_kind(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: uuid.UUID, lock: KindLock = None
) -> CustomKind:
    """The person's kind; NoSuchKindError for an unknown one or another person's.

    `lock`: "update" to change or delete it; "link" to link a holding or draft to it, so a
    deletion under way finishes first (then it is unknown) or waits for the link's commit
    (then it moves the link too). A plain read would link to a kind about to go."""
    query = select(custom_holding_kinds).where(
        _theirs(user_id), custom_holding_kinds.c.kind_id == kind_id
    )
    if lock is not None:
        query = query.with_for_update(read=lock == "link", key_share=lock == "link")
    row = (await connection.execute(query)).mappings().first()
    if row is None:
        raise NoSuchKindError
    return _custom_kind(row)


async def change_kind(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: uuid.UUID, changes: KindChanges
) -> CustomKind:
    """A new name, colour, icon or liquid answer; a rename moves nothing (holdings link by id)."""
    await take_turn(connection, LIST_NAME, user_id)
    kind = await owned_kind(connection, user_id, kind_id, lock="update")
    name = tidy_name(kind.name if changes.name is None else changes.name)
    if name.lower() != kind.name.lower():
        await _check_name(connection, user_id, name, renaming=kind_id)
    colour, icon = changes.colour or kind.colour, changes.icon or kind.icon
    check_look(colour, icon, KIND_ICONS)
    # A rename keeps the kind's answer: D108's names only set where a new kind starts, so
    # renaming "Portofolio" to "Saham" leaves it as the person had it.
    asked = kind.is_liquid if changes.is_liquid is None else changes.is_liquid
    is_liquid = asked and kind.side == HoldingSide.OWNED  # a debt is never liquid (D95)
    changed = await connection.execute(
        update(custom_holding_kinds)
        .where(custom_holding_kinds.c.kind_id == kind_id)
        .values(name=name, colour=colour, icon=icon, is_liquid=is_liquid)
        .returning(*custom_holding_kinds.c)
    )
    return _custom_kind(changed.mappings().one())


async def _move_values(
    connection: AsyncConnection, user_id: uuid.UUID, deleted: CustomKind, move_to: str
) -> KindMove:
    """What the holdings of the deleted kind become: a fixed kind of its side that is valued
    by hand, or another of the person's kinds of its side."""
    side = deleted.side
    if move_to in {kind.value for kind in unpriced_kinds_for(side)}:
        return {"kind": HoldingKind(move_to), "custom_kind_id": None}
    try:
        other_id = uuid.UUID(move_to)
        other = await owned_kind(connection, user_id, other_id)
    except (ValueError, NoSuchKindError):
        raise ChangeProblemError("move_to_not_fitting") from None
    if other_id == deleted.kind_id or other.side != side:
        raise ChangeProblemError("move_to_not_fitting")
    return {"kind": HoldingKind.OTHER, "custom_kind_id": other_id}


# Drafts keep the person's changes as JSON (holding_confirm.change_holding_draft): the
# deleted kind's id comes out of them, and the draft stays an Other.
FORGET_IN_DRAFTS = text(
    "UPDATE holding_drafts SET changes = changes - 'custom_kind_id' "
    "WHERE user_id = :user_id AND changes ->> 'custom_kind_id' = :kind_id"
)
# ✅ locks its draft, then its new holding's link needs the kind: locking those drafts
# before the kind takes the same order, so a deletion waits for a save instead of
# deadlocking with it.
LOCK_DRAFTS_NAMING_IT = text(
    "SELECT draft_id FROM holding_drafts "
    "WHERE user_id = :user_id AND changes ->> 'custom_kind_id' = :kind_id FOR UPDATE"
)


async def delete_kind(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: uuid.UUID, move_to: str
) -> int:
    """Deletes it after moving its holdings to `move_to`; returns how many moved.

    Deletions take turns too: two deleting kinds into each other at once would each lock
    its own kind, then wait on the other's to move holdings into it."""
    await take_turn(connection, LIST_NAME, user_id)
    naming_it = {"user_id": user_id, "kind_id": str(kind_id)}
    await connection.execute(LOCK_DRAFTS_NAMING_IT, naming_it)
    deleted = await owned_kind(connection, user_id, kind_id, lock="update")
    values = await _move_values(connection, user_id, deleted, move_to)
    moved = await connection.execute(
        update(holdings)
        .where(holdings.c.user_id == user_id, holdings.c.custom_kind_id == kind_id)
        .values(**values)
    )
    await connection.execute(FORGET_IN_DRAFTS, naming_it)
    await connection.execute(
        delete(custom_holding_kinds).where(custom_holding_kinds.c.kind_id == kind_id)
    )
    return moved.rowcount
