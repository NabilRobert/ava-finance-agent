"""A person's holdings in their export (D57, rule 7): each holding, and each dated amount
valued with the price of its own day, kept whether assets are on or off."""

import csv
import io
import uuid
import zipfile
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import update

from ava.content.asset_tables import holdings
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, ava_client
from ...support.holding_fixtures import add_gold, add_price, switch_assets

BEFORE_THE_AMOUNT = datetime(2026, 11, 30, tzinfo=UTC)  # the gold's amount is dated 1 Dec


async def _person_with_gold(
    databases: Databases, name: str = "emas", description: str | None = None
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        holding_id = await add_gold(connection, user_id, 10_000)
        await connection.execute(
            update(holdings)
            .where(holdings.c.holding_id == holding_id)
            .values(name=name, description=description)
        )
        await add_price(connection, "XAU", "IDR", Decimal("1500000"), at=BEFORE_THE_AMOUNT)
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))  # today's, later
    return user_id


async def _export(databases: Databases, user_id: uuid.UUID) -> zipfile.ZipFile:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/exports", params={"user_id": str(user_id)}, headers={"X-Caller-Key": CALLER_KEY}
        )
    return zipfile.ZipFile(io.BytesIO(response.content))


def _rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(archive.read(name).decode())))


async def test_the_export_holds_each_holding_and_its_value_with_the_price_used(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    archive = await _export(databases, user_id)
    [holding] = _rows(archive, "aset.csv")
    [history] = _rows(archive, "aset-riwayat.csv")
    assert (holding["kind"], holding["unit"], holding["added_on"]) == ("gold", "XAU", "2026-12-01")
    assert (history["on_day"], history["amount"], history["value"]) == (
        "2026-12-01",
        "10",
        "15000000",
    )
    assert (history["price"], history["price_source"]) == ("1500000", "goldprice_dev")
    assert history["price_fetched_at"].startswith("2026-11-30")


async def test_holdings_are_exported_with_assets_switched_off(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await switch_assets(connection, user_id, is_on=False)
    archive = await _export(databases, user_id)
    assert len(_rows(archive, "aset.csv")) == 1


async def test_someone_with_no_holdings_gets_no_holdings_files(databases: Databases) -> None:
    archive = await _export(databases, await add_person(databases.app))
    assert archive.namelist() == ["catatan.csv"]


async def test_the_export_holds_each_holdings_description(databases: Databases) -> None:
    user_id = await _person_with_gold(databases, description="dari ibu, 2019")
    archive = await _export(databases, user_id)
    assert _rows(archive, "aset.csv")[0]["description"] == "dari ibu, 2019"


async def test_a_holding_named_like_a_formula_is_quoted(databases: Databases) -> None:
    user_id = await _person_with_gold(databases, name="=HYPERLINK(1)")
    archive = await _export(databases, user_id)
    assert _rows(archive, "aset.csv")[0]["name"] == "'=HYPERLINK(1)"
    assert _rows(archive, "aset-riwayat.csv")[0]["name"] == "'=HYPERLINK(1)"
