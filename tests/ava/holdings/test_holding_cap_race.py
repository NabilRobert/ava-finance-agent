"""The 100-open-holdings cap (AS26) under two adds at once, as from a ✅ on Telegram and the
web's Add form together. The first add's transaction stays open until the second waits, as in
tests/ava/lists/test_own_lists_races.py: without taking turns both count 99 and both insert."""

import asyncio
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import holdings
from ava.database.owner_scope import scope_to
from ava.holdings.confirm import insert_holding
from ava.holdings.draft_types import HoldingDraft
from ava.holdings.drafts import MAX_HOLDINGS
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.holding_fixtures import add_gold
from ...support.waiting import wait_until_blocked


async def _scoped(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)


async def _add(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    land: HoldingDraft = {
        "user_id": user_id,
        "side": "owned",
        "kind": "property",
        "name": "tanah",
        "unit": "IDR",
        "on_day": date.today(),
    }
    await insert_holding(connection, land, datetime.now(UTC))


async def _add_in_own_transaction(engine: AsyncEngine, user_id: uuid.UUID) -> str:
    """'done', or the reason Yosan refused it."""
    try:
        async with engine.begin() as connection:
            await _scoped(connection, user_id)
            await _add(connection, user_id)
    except RefusedError as refused:
        return refused.reason.value
    return "done"


async def test_two_holdings_added_at_once_at_ninety_nine_stop_at_the_cap(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await _scoped(connection, user_id)
        for _ in range(MAX_HOLDINGS - 1):
            await add_gold(connection, user_id, 1_000)
    async with databases.app.connect() as first:
        await first.begin()
        await _scoped(first, user_id)
        await _add(first, user_id)
        second = asyncio.create_task(_add_in_own_transaction(databases.app, user_id))
        await wait_until_blocked(databases.owner, "the second add to wait its turn")
        await first.commit()
    outcome = await second
    async with databases.owner.connect() as connection:
        stored = await connection.scalar(select(func.count()).select_from(holdings))
    assert (outcome, stored) == ("too_many_holdings", MAX_HOLDINGS)
