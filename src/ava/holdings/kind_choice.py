"""How a holding takes one of the person's own kinds (D61): from the web's Add form and
drawer (`custom_kind_id`), a draft's buttons, or a name found in a holding message.

A holding of a custom kind is stored as kind `other` with the link (migration 0036), so
the worth values it like any typed holding. These rules keep the pair in step wherever a
kind is set:
- a custom kind sent makes the kind `other`; a fixed kind sent without one clears it;
- the custom kind must be the person's, of the holding's side, and the holding counted in
  a listed currency (a custom kind is valued by hand, never by a fetched price);
- a fixed kind set must be of the holding's side too (`check_kind_side`).
"""

import uuid
from collections.abc import Collection
from typing import Final, TypedDict

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.holdings.asset_units import CURRENCY_DIGITS
from ava.holdings.custom_holding_kinds import CustomKind, NoSuchKindError, owned_kind
from ava.holdings.kind_names import fixed_kinds_for
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.vocabulary import HoldingKind, HoldingSide

CUSTOM_KIND: Final = "custom_kind_id"


class KindInStep(TypedDict, total=False):
    """What `kind_in_step` lays over a change so its kind and own kind agree."""

    kind: HoldingKind  # `other`, as every holding of an own kind is
    custom_kind_id: None  # a fixed kind sent alone drops the own kind


def kind_in_step(custom_kind_id: object | None, sent: Collection[str]) -> KindInStep:
    """What keeps a change's kind and own kind in step, given which of them were `sent` and
    the own kind it ends with; lay it over the change."""
    if CUSTOM_KIND in sent and custom_kind_id is not None:
        return {"kind": HoldingKind.OTHER}
    if "kind" in sent and CUSTOM_KIND not in sent:
        return {CUSTOM_KIND: None}
    return {}


def check_kind_side(kind: HoldingKind, side: HoldingSide) -> None:
    """A fixed kind of the holding's side (`fixed_kinds_for`): a loan is owed, the rest
    owned. An owned loan would add to what the person owns, as the worth counts by side."""
    if kind not in fixed_kinds_for(side):
        raise ChangeProblemError("kind_not_for_side")


async def check_custom_kind(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: object, side: object, unit: str
) -> CustomKind:
    """The person's kind of this side, for a holding in a listed currency; refused otherwise
    (`unknown_kind`, `kind_not_for_side`, `unit_not_for_kind`). Locked against deletion
    until the caller commits the link (custom_holding_kinds.owned_kind)."""
    try:
        kind = await owned_kind(connection, user_id, uuid.UUID(str(kind_id)), lock="link")
    except (ValueError, NoSuchKindError):
        raise ChangeProblemError("unknown_kind") from None
    if kind.side != HoldingSide(str(side)):
        raise ChangeProblemError("kind_not_for_side")
    if unit not in CURRENCY_DIGITS:
        raise ChangeProblemError("unit_not_for_kind")
    return kind


async def kind_name(
    connection: AsyncConnection, user_id: uuid.UUID, kind_id: object | None
) -> str | None:
    """The custom kind's name for a card; None for none, or one deleted meanwhile."""
    if kind_id is None:
        return None
    try:
        return (await owned_kind(connection, user_id, uuid.UUID(str(kind_id)))).name
    except NoSuchKindError:
        return None
