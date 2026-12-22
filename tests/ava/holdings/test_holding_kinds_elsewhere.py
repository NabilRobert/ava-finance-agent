"""A person's own kinds (D61) wherever holdings go: behind row-level security, named in
Ask's holdings and the export, and removed with the holdings (D57) or with the person."""

import csv
import io
import uuid
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select

from ava.ask.holdings import holdings_for_model
from ava.content.asset_tables import custom_holding_kinds, holdings
from ava.content.tables import users
from ava.deletion.owner_jobs import run_deletions
from ava.holdings.export import HOLDINGS_FILE, holdings_files
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from tests.ava.holdings.test_holding_deletion import CollectedAlerts
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.holding_fixtures import (
    add_stocks,
    deletion_due_in,
    owner_settings,
    switch_assets,
)

STOCKS_RUPIAH = 25_000_000


def _person(user_id: uuid.UUID) -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=user_id)


async def _person_with_stocks(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, _person(user_id))
        await switch_assets(connection, user_id, is_on=True)
        await add_stocks(connection, user_id, STOCKS_RUPIAH)
    return user_id


async def _kinds_of(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        counted = await connection.scalar(
            select(func.count())
            .select_from(custom_holding_kinds)
            .where(custom_holding_kinds.c.user_id == user_id)
        )
    return counted or 0


async def test_a_person_sees_only_their_own_kinds(databases: Databases) -> None:
    me = await _person_with_stocks(databases)
    await _person_with_stocks(databases)  # someone else, whose kind stays out of sight
    async with databases.app.connect() as connection:
        await scope_to(connection, _person(me))
        seen = set((await connection.scalars(select(custom_holding_kinds.c.user_id))).all())
    assert seen == {me}


async def test_ask_names_a_holding_by_the_persons_own_kind(databases: Databases) -> None:
    user_id = await _person_with_stocks(databases)
    async with databases.app.connect() as connection:
        await scope_to(connection, _person(user_id))
        result = await holdings_for_model(connection, _person(user_id), date(2026, 12, 13))
    assert result["status"] == "ok"
    assert [(line["kind"], line["value"]) for line in result["lines"]] == [("Saham", STOCKS_RUPIAH)]


async def test_the_export_names_each_holdings_own_kind(databases: Databases) -> None:
    user_id = await _person_with_stocks(databases)
    async with databases.app.connect() as connection:
        await scope_to(connection, _person(user_id))
        files = await holdings_files(connection, user_id)
    rows = list(csv.DictReader(io.StringIO(files[HOLDINGS_FILE])))
    assert [(row["kind"], row["custom_kind"]) for row in rows] == [("other", "Saham")]


async def test_deleting_the_holdings_deletes_the_persons_own_kinds_too(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_stocks(databases)
    async with ava_client(databases.app) as client:
        await client.post(f"/v1/people/{user_id}/holdings/deletion", headers=headers())
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    await run_deletions(owner_settings(databases.owner, tmp_path), CollectedAlerts())
    assert await _kinds_of(databases, user_id) == 0


async def test_deleting_a_person_deletes_their_kinds_and_the_holdings_of_them(
    databases: Databases,
) -> None:
    user_id = await _person_with_stocks(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(delete(users).where(users.c.user_id == user_id))
        left = await connection.scalar(
            select(func.count()).select_from(holdings).where(holdings.c.user_id == user_id)
        )
    assert (left, await _kinds_of(databases, user_id)) == (0, 0)
