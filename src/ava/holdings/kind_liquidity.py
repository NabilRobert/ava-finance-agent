"""A person's answer for each owned fixed kind (D103): liquid or not, over Yosan's default.

Account lists every owned fixed kind with a switch, as it does the person's own kinds (D95).
A row is kept only for a kind they changed; worth.is_liquid reads it through
worth_store.load_holdings, and a holding's own answer (holdings.is_liquid) still comes first.
A loan is owed, so it has no switch: what is owed is never liquid.
"""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import kind_liquidity
from ava.holdings.kind_names import OWNED_KINDS
from ava.holdings.worth import LIQUID_KINDS
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.vocabulary import HoldingKind

NOT_OWNED = "not_owned"  # a 422 (api/problems.py): a loan is owed, never liquid


async def fixed_kind_answers(
    connection: AsyncConnection, user_id: uuid.UUID
) -> dict[HoldingKind, bool]:
    """Whether each owned fixed kind counts as liquid for this person: their answer, or
    Yosan's default (LIQUID_KINDS) where they gave none."""
    chosen = await connection.execute(
        select(kind_liquidity.c.kind, kind_liquidity.c.is_liquid).where(
            kind_liquidity.c.user_id == user_id
        )
    )
    answers = {HoldingKind(kind): bool(is_liquid) for kind, is_liquid in chosen}
    return {kind: answers.get(kind, kind in LIQUID_KINDS) for kind in OWNED_KINDS}


async def choose_kind_liquidity(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    kind: HoldingKind,
    is_liquid: bool,
    now: datetime,
) -> None:
    """Keeps the person's answer for one owned fixed kind; a second answer replaces the first."""
    if kind not in OWNED_KINDS:
        raise ChangeProblemError(NOT_OWNED)
    chosen = {"is_liquid": is_liquid, "created_at": now}
    await connection.execute(
        insert(kind_liquidity)
        .values(user_id=user_id, kind=kind, **chosen)
        .on_conflict_do_update(
            index_elements=[kind_liquidity.c.user_id, kind_liquidity.c.kind], set_=chosen
        )
    )
