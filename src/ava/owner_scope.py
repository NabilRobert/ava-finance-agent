"""Scoping a transaction to one owner, for Postgres row-level security (D38, rule 3).

Migration 0021 lets Ava's login see a content row only when it belongs to the owner
the transaction is scoped to. `scope_to` sets that scope with `set_config(..., true)`,
so it ends with the transaction and a pooled connection never carries it into the
next request. The gates call it once they know whose request it is (`gates.py:
check_people`); work that runs outside the gates (Ava's tools, the judge, the MCP
server) calls it itself.

`user_id` is the person acting. It matters only for Ask threads, which are one
person's even inside a business (D37).
"""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

SET_OWNER = text(
    "SELECT set_config('ava.owner_kind', :owner_kind, true),"
    " set_config('ava.owner_id', :owner_id, true)"
)
SET_PERSON = text("SELECT set_config('ava.user_id', :user_id, true)")


def owner_for(user_id: uuid.UUID, business_id: uuid.UUID | None) -> Owner:
    """A business request's records belong to the business, others to the person (I2)."""
    if business_id is not None:
        return Owner(kind=OwnerKind.BUSINESS, owner_id=business_id)
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def scope_to(
    connection: AsyncConnection, owner: Owner, user_id: uuid.UUID | None = None
) -> None:
    """From here to the end of the transaction, Ava sees only this owner's rows. Without a
    `user_id`, the person set earlier in the transaction (by the gates) stays."""
    await connection.execute(
        SET_OWNER, {"owner_kind": str(owner.kind), "owner_id": str(owner.owner_id)}
    )
    if user_id is not None:
        await connection.execute(SET_PERSON, {"user_id": str(user_id)})
