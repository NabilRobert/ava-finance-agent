"""Text typed to attack what reads it: SQL in a name or description is kept as words and
reaches no query, and a name, kind or description that starts like a formula is quoted in
the export (spreadsheet_text.py), so opening the CSV runs nothing."""

import csv
import io
import uuid
import zipfile

import pytest
from sqlalchemy import func, select

from ava.content.asset_tables import holdings
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, ava_client, headers
from tests.support.holding_api import STOCKS, add_holding, add_kind, person_with_assets

SQL = "x'); DROP TABLE holdings; --"
SQL_ALWAYS_TRUE = "' OR '1'='1"
FORMULAS = ['=HYPERLINK("http://x")', "+cmd|' /C calc'!A0", "-2+3", "@SUM(1)"]


async def _export_rows(databases: Databases, user_id: uuid.UUID) -> list[dict[str, str]]:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/exports", params={"user_id": str(user_id)}, headers={"X-Caller-Key": CALLER_KEY}
        )
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    return list(csv.DictReader(io.StringIO(archive.read("aset.csv").decode("utf-8-sig"))))


async def test_sql_in_a_name_kind_or_description_is_kept_as_words(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind = (await add_kind(client, user_id, name=SQL)).json()["kind"]
        added = await add_holding(
            client,
            user_id,
            STOCKS,
            name=SQL_ALWAYS_TRUE,
            description=SQL,
            custom_kind_id=kind["kind_id"],
        )
        worth = await client.get(f"/v1/people/{user_id}/worth", headers=headers())
    async with databases.owner.connect() as connection:  # the table is still there, one row
        rows = await connection.scalar(select(func.count()).select_from(holdings))
    holding = added.json()
    assert (holding["name"], holding["description"], rows) == (SQL_ALWAYS_TRUE, SQL, 1)
    assert [line["name"] for line in worth.json()["lines"]] == [SQL_ALWAYS_TRUE]


@pytest.mark.parametrize("formula", FORMULAS)
async def test_a_kind_or_description_starting_like_a_formula_is_quoted_in_the_export(
    databases: Databases, formula: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind = (await add_kind(client, user_id, name=formula)).json()["kind"]
        await add_holding(
            client,
            user_id,
            STOCKS,
            name=formula,
            description=formula,
            custom_kind_id=kind["kind_id"],
        )
    [row] = await _export_rows(databases, user_id)
    cells = [row["name"], row["custom_kind"], row["description"]]
    assert [cell[:1] for cell in cells] == ["'", "'", "'"], cells
