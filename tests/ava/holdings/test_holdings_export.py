"""A person's holdings in their export (D57, rule 7): each holding, and each dated amount
valued with the price of its own day, kept whether assets are on or off; and the liquid
answers (D95, D103) for each holding and each kind of owned thing."""

import csv
import io
import uuid
import zipfile
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import update

from ava.content.asset_tables import custom_holding_kinds, holdings
from ava.database.owner_scope import scope_to
from ava.holdings.kind_liquidity import choose_kind_liquidity
from ava.holdings.kind_names import OWNED_KINDS
from ava.metadata.records import Owner
from ava.metadata.vocabulary import HoldingKind, OwnerKind

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, ava_client
from ...support.holding_fixtures import NOW, add_gold, add_price, add_stocks, switch_assets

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


async def _change_gold(databases: Databases, user_id: uuid.UUID, **values: object) -> None:
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await connection.execute(
            update(holdings).where(holdings.c.user_id == user_id).values(**values)
        )


async def _choose_for_gold(databases: Databases, user_id: uuid.UUID, is_liquid: bool) -> None:
    """Saved the way Account saves it: Yosan's login, scoped to the person."""
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await choose_kind_liquidity(connection, user_id, HoldingKind.GOLD, is_liquid, NOW)


async def _add_own_kind(
    databases: Databases, user_id: uuid.UUID, name: str, side: str = "owned"
) -> None:
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await connection.execute(
            custom_holding_kinds.insert().values(
                kind_id=uuid.uuid4(), user_id=user_id, name=name, side=side, colour="teal",
                icon="tag", created_at=NOW, is_liquid=True,
            )
        )  # fmt: skip


def _liquid_by_kind(archive: zipfile.ZipFile) -> dict[tuple[str, str], tuple[str, str]]:
    rows = _rows(archive, "aset-likuid.csv")
    return {
        (row["kind"], row["custom_kind"]): (row["is_liquid"], row["is_default"]) for row in rows
    }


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


async def test_the_export_lists_a_holdings_own_liquid_answer(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _change_gold(databases, user_id, is_liquid=False)
    [holding] = _rows(await _export(databases, user_id), "aset.csv")
    assert (holding["liquid_chosen"], holding["is_liquid"]) == ("no", "no")


async def test_a_holding_that_follows_its_kind_has_no_own_liquid_answer(
    databases: Databases,
) -> None:
    [holding] = _rows(await _export(databases, await _person_with_gold(databases)), "aset.csv")
    assert (holding["liquid_chosen"], holding["is_liquid"]) == ("", "yes")


async def test_a_holding_counts_as_liquid_by_its_kinds_answer(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _choose_for_gold(databases, user_id, is_liquid=False)
    [holding] = _rows(await _export(databases, user_id), "aset.csv")
    assert (holding["liquid_chosen"], holding["is_liquid"]) == ("", "no")


async def test_an_owed_holding_shows_no_liquid_answer(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _change_gold(databases, user_id, side="owed", kind="loan", unit="IDR", is_liquid=True)
    [holding] = _rows(await _export(databases, user_id), "aset.csv")
    assert (holding["liquid_chosen"], holding["is_liquid"]) == ("", "")


async def test_the_export_lists_each_fixed_kinds_liquid_answer_and_whether_it_is_the_default(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    await _choose_for_gold(databases, user_id, is_liquid=False)
    answers = _liquid_by_kind(await _export(databases, user_id))
    assert answers[("gold", "")] == ("no", "no")
    assert answers[("cash", "")] == ("yes", "yes")
    assert answers[("property", "")] == ("no", "yes")


async def test_the_export_lists_a_persons_own_owned_kinds_liquid_switch(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    await _add_own_kind(databases, user_id, "Kripto")
    answers = _liquid_by_kind(await _export(databases, user_id))
    assert answers[("other", "Kripto")] == ("yes", "")


async def test_the_liquid_answers_leave_out_loans_and_own_owed_kinds(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _add_own_kind(databases, user_id, "Arisan", side="owed")
    answers = _liquid_by_kind(await _export(databases, user_id))
    assert ("loan", "") not in answers
    assert ("other", "Arisan") not in answers


async def test_the_liquid_answers_list_fixed_kinds_in_order_then_own_kinds_a_to_z(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await add_stocks(connection, user_id, 1_000_000)  # the kind "Saham"
    await _add_own_kind(databases, user_id, "Kripto")
    rows = _rows(await _export(databases, user_id), "aset-likuid.csv")
    fixed = [(kind.value, "") for kind in OWNED_KINDS]
    assert [(row["kind"], row["custom_kind"]) for row in rows] == [
        *fixed,
        ("other", "Kripto"),
        ("other", "Saham"),
    ]


async def test_an_own_kind_named_like_a_formula_is_quoted_in_the_liquid_answers(
    databases: Databases,
) -> None:
    user_id = await _person_with_gold(databases)
    await _add_own_kind(databases, user_id, "=HYPERLINK(1)")
    assert ("other", "'=HYPERLINK(1)") in _liquid_by_kind(await _export(databases, user_id))
