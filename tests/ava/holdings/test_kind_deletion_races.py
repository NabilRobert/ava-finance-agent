"""Deleting one of a person's own kinds (D61) while something else uses it: a draft being
saved, a draft picking it, or another deletion moving holdings into it. Each ends as if
the two had run one after the other: no deadlock, and no draft left naming a deleted kind.

Each test holds one transaction open at the step that matters, as the overlapping tests in
tests/ava/lists/test_own_lists_races.py do, until the other is waiting on its lock in Postgres
(tests/support/waiting.py: wait_until_blocked), so the timing is the same on every run.
"""

import asyncio
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import custom_holding_kinds, holding_drafts, holdings
from ava.database.owner_scope import scope_to
from ava.holdings.confirm import insert_holding
from ava.holdings.custom_holding_kinds import delete_kind
from ava.holdings.draft_types import HoldingDraft, HoldingDraftChanges
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_api import STOCKS, add_holding, add_kind, person_with_assets
from ...support.waiting import wait_until_blocked


async def _scoped(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)


async def _deleted(engine: AsyncEngine, user_id: uuid.UUID, kind_id: str, move_to: str) -> str:
    """'done', or the reason Yosan refused it."""
    try:
        async with engine.begin() as connection:
            await _scoped(connection, user_id)
            await delete_kind(connection, user_id, uuid.UUID(kind_id), move_to)
    except ChangeProblemError as refused:
        return refused.reason
    return "done"


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> str:
    body = {"user_id": str(user_id), "text": text}
    drafted = await client.post("/v1/holdings/drafts", json=body, headers=headers())
    return str(drafted.json()["draft_id"])


async def _kind_id(client: httpx.AsyncClient, user_id: uuid.UUID, name: str) -> str:
    return str((await add_kind(client, user_id, name=name)).json()["kind"]["kind_id"])


async def _locked_draft(connection: AsyncConnection, draft_id: str) -> HoldingDraft:
    """The draft locked as ✅ locks it (holding_confirm._locked_draft), with its changes."""
    query = select(holding_drafts).where(holding_drafts.c.draft_id == uuid.UUID(draft_id))
    row = (await connection.execute(query.with_for_update())).mappings().one()
    changes: HoldingDraftChanges = row["changes"] or {}
    return {**HoldingDraft(**row), **changes}


async def test_a_kind_deleted_while_its_draft_is_saved_waits_for_the_save(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = await _kind_id(client, user_id, "saham")
        draft_id = await _draft(client, user_id, "saham bbca 10jt")
    async with databases.app.connect() as saving:
        await saving.begin()
        await _scoped(saving, user_id)
        merged = await _locked_draft(saving, draft_id)
        deleting = asyncio.create_task(_deleted(databases.app, user_id, kind_id, "other"))
        await wait_until_blocked(databases.owner, "the deletion to wait for the draft")
        await insert_holding(saving, merged, datetime.now(UTC))
        await saving.commit()
    outcome = await deleting  # before reading: until it commits, the holding keeps the kind
    async with databases.owner.connect() as connection:
        saved = (await connection.execute(select(holdings.c.kind, holdings.c.custom_kind_id))).one()
    assert outcome == "done"
    assert (saved.kind, saved.custom_kind_id) == ("other", None)


async def test_a_kind_picked_for_a_draft_while_it_is_deleted_is_unknown(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = await _kind_id(client, user_id, "saham")
        draft_id = await _draft(client, user_id, "tabungan 5jt")
        async with databases.app.connect() as deleting:
            await deleting.begin()
            await _scoped(deleting, user_id)
            await delete_kind(deleting, user_id, uuid.UUID(kind_id), "other")
            body = {"user_id": str(user_id), "custom_kind_id": kind_id}
            path = f"/v1/holdings/drafts/{draft_id}"
            picking = asyncio.create_task(client.patch(path, json=body, headers=headers()))
            await wait_until_blocked(databases.owner, "the pick to wait for the deletion")
            await deleting.commit()
        picked = await picking
    async with databases.owner.connect() as connection:
        changes = await connection.scalar(select(holding_drafts.c.changes))
    assert picked.json().get("detail") == "unknown_kind"
    assert "custom_kind_id" not in (changes or {})


async def test_two_kinds_deleted_into_each_other_at_once_take_turns(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        first = await _kind_id(client, user_id, "saham")
        second = await _kind_id(client, user_id, "kripto")
        await add_holding(client, user_id, STOCKS, custom_kind_id=first)
        await add_holding(client, user_id, STOCKS, custom_kind_id=second)
    async with databases.app.connect() as using_both:  # as a link holds them
        await using_both.begin()
        await _scoped(using_both, user_id)
        kinds = select(custom_holding_kinds).with_for_update(read=True, key_share=True)
        await using_both.execute(kinds)
        outcomes = asyncio.gather(
            _deleted(databases.app, user_id, first, second),
            _deleted(databases.app, user_id, second, first),
            return_exceptions=True,
        )
        # One waits on the link's lock, the other on the first's turn.
        await wait_until_blocked(databases.owner, "both deletions to wait", sessions=2)
        await using_both.commit()
    assert sorted(map(str, await outcomes)) == ["done", "move_to_not_fitting"]


# pg_locks, not pg_stat_activity: the latter hides other roles' waits from a non-superuser.
WAITING_ON_A_LOCK = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
POLL_SECONDS = 0.05
GIVE_UP_AFTER = 100  # polls: five seconds


async def _wait_until_blocked_or_done(databases: Databases, task: asyncio.Task[object]) -> None:
    """Polls until the draft waits on a lock (behind the deletion) or has already finished
    (it didn't wait): either way the deletion may commit now."""
    for _ in range(GIVE_UP_AFTER):
        if task.done():
            return
        async with databases.owner.connect() as connection:
            if await connection.scalar(WAITING_ON_A_LOCK):
                return
        await asyncio.sleep(POLL_SECONDS)
    raise AssertionError("the draft neither finished nor waited for the kind's deletion")


async def test_a_draft_made_during_a_kind_deletion_never_names_the_kind(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = await _kind_id(client, user_id, "saham")
        body = {"user_id": str(user_id), "text": "saham bbca 10jt"}
        async with databases.app.connect() as deleting:
            await deleting.begin()
            await _scoped(deleting, user_id)
            await delete_kind(deleting, user_id, uuid.UUID(kind_id), "other")
            drafting = asyncio.create_task(
                client.post("/v1/holdings/drafts", json=body, headers=headers())
            )
            await _wait_until_blocked_or_done(databases, drafting)
            await deleting.commit()
        drafted = (await drafting).json()
    # The kind is gone by the time the draft reads the kinds: it asks for one, or names none.
    assert drafted["status"] == "ask_kind" or "custom_kind_id" not in (drafted.get("changes") or {})
    async with databases.owner.connect() as connection:
        named = await connection.scalar(
            select(holding_drafts.c.draft_id).where(
                holding_drafts.c.changes["custom_kind_id"].astext == kind_id
            )
        )
    assert named is None
