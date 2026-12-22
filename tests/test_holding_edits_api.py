"""The web's holdings on Yosan's API (slice A3, AS6, AS8): adding one, its detail, a new
dated amount beside the old one, fixing or deleting a row, changing details and closing."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from ava.content.asset_tables import holding_amounts, holdings
from ava.holdings.confirm import ChangeProblemError
from ava.holdings.edits import HoldingRef, delete_amount
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import GOLD, LAND, add_holding, holding_path, person_with_assets
from tests.support.holding_fixtures import add_gold, add_price

LOCK_WAIT_SECONDS = 0.3  # long enough for the second delete to reach the holding's lock


def _today() -> str:
    return datetime.now(UTC).date().isoformat()  # add_person's people are on UTC


async def test_an_added_holding_shows_in_its_detail_and_in_the_worth(databases: Databases) -> None:
    async with databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_holding(client, user_id)
        holding_id = added.json()["holding_id"]
        detail = (await client.get(holding_path(user_id, holding_id), headers=headers())).json()
        worth = (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()
    assert added.status_code == 201
    assert (detail["kind"], detail["unit"], detail["added_on"]) == ("gold", "XAU", _today())
    assert [row["amount_minor"] for row in detail["amounts"]] == [10_000]
    assert detail["line"]["value"] == 16_000_500
    assert [line["holding_id"] for line in worth["lines"]] == [holding_id]


async def test_the_first_amount_keeps_the_id_of_the_request_that_added_it(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = (await add_holding(client, user_id)).json()
    async with databases.owner.connect() as connection:
        request_id = await connection.scalar(select(holding_amounts.c.request_id))
    assert str(request_id) == added["request_id"]


async def test_a_repeated_idempotency_key_adds_the_holding_once(databases: Databases) -> None:
    key = headers(idempotency_key=str(uuid.uuid4()))
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        path = f"/v1/people/{user_id}/holdings"
        first = await client.post(path, json=GOLD, headers=key)
        second = await client.post(path, json=GOLD, headers=key)
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(holdings))
    assert first.json()["holding_id"] == second.json()["holding_id"]
    assert kept == 1


async def test_a_key_reused_for_another_holding_adds_that_holding_too(
    databases: Databases,
) -> None:
    # A repeat is the same request sent again; a reused key on a different one isn't, and
    # answering it with the first holding would drop the second without a word.
    key = headers(idempotency_key=str(uuid.uuid4()))
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        path = f"/v1/people/{user_id}/holdings"
        gold = await client.post(path, json=GOLD, headers=key)
        land = await client.post(path, json=LAND, headers=key)
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(holdings))
    assert gold.json()["holding_id"] != land.json()["holding_id"]
    assert kept == 2


async def test_a_new_amount_adds_a_dated_row_and_keeps_the_old_one(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id)).json()["holding_id"]
        updated = await client.post(
            holding_path(user_id, holding_id, "/amounts"),
            json={"amount_minor": 12_000},
            headers=headers(),
        )
    rows = updated.json()["amounts"]
    assert updated.status_code == 200
    assert [row["amount_minor"] for row in rows] == [12_000, 10_000]  # newest first
    assert all(row["edited_at"] is None for row in rows)


async def test_fixing_a_row_changes_it_in_place_and_marks_it_edited(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        detail = (await add_holding(client, user_id)).json()
        amount_id = detail["amounts"][0]["amount_id"]
        fixed = await client.patch(
            holding_path(user_id, detail["holding_id"], f"/amounts/{amount_id}"),
            json={"amount_minor": 11_000},
            headers=headers(),
        )
    rows = fixed.json()["amounts"]
    assert [(row["amount_id"], row["amount_minor"]) for row in rows] == [(amount_id, 11_000)]
    assert rows[0]["edited_at"] is not None


async def test_deleting_one_of_two_rows_keeps_the_other(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        detail = (await add_holding(client, user_id)).json()
        first_id = detail["amounts"][0]["amount_id"]
        rows_path = holding_path(user_id, detail["holding_id"], "/amounts")
        await client.post(rows_path, json={"amount_minor": 12_000}, headers=headers())
        deleted = await client.delete(f"{rows_path}/{first_id}", headers=headers())
    assert [row["amount_minor"] for row in deleted.json()["amounts"]] == [12_000]


async def test_deleting_the_only_row_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        detail = (await add_holding(client, user_id)).json()
        amount_id = detail["amounts"][0]["amount_id"]
        path = holding_path(user_id, detail["holding_id"], f"/amounts/{amount_id}")
        refused = await client.delete(path, headers=headers())
    assert (refused.status_code, refused.json()["detail"]) == (422, "last_amount")


async def test_changing_details_keeps_what_was_left_out_and_clears_what_is_null(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LAND, yearly_rate_bps=800)).json()[
            "holding_id"
        ]
        changed = await client.patch(
            holding_path(user_id, holding_id),
            json={"name": "kebun", "yearly_rate_bps": None},
            headers=headers(),
        )
    detail = changed.json()
    assert (detail["name"], detail["kind"], detail["yearly_rate_bps"]) == (
        "kebun",
        "property",
        None,
    )


async def test_a_closed_holding_leaves_todays_total_and_keeps_its_rows(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        yesterday = (datetime.now(UTC) - timedelta(days=1)).date()
        async with databases.owner.begin() as connection:  # added before today: no form can
            holding_id = await add_gold(connection, user_id, 1_000, on=yesterday)
        closed = await client.post(
            holding_path(user_id, str(holding_id), "/close"),
            json={"closed_on": yesterday.isoformat()},
            headers=headers(),
        )
        worth = (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()
    detail = closed.json()
    assert (detail["closed_on"], detail["line"]) == (yesterday.isoformat(), None)
    assert len(detail["amounts"]) == 1
    assert worth["lines"] == []


async def test_closing_before_the_holding_was_added_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id)).json()["holding_id"]
        day_before = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
        refused = await client.post(
            holding_path(user_id, holding_id, "/close"),
            json={"closed_on": day_before},
            headers=headers(),
        )
    assert (refused.status_code, refused.json()["detail"]) == (422, "closed_before_added")


async def test_a_second_delete_waits_for_the_first_and_keeps_the_last_row(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        detail = (await add_holding(client, user_id)).json()
        rows_path = holding_path(user_id, detail["holding_id"], "/amounts")
        second = await client.post(rows_path, json={"amount_minor": 12_000}, headers=headers())
    first_row, second_row = [uuid.UUID(row["amount_id"]) for row in second.json()["amounts"]]
    ref = HoldingRef(user_id, uuid.UUID(detail["holding_id"]))
    async with databases.owner.connect() as first, databases.owner.connect() as other:
        await first.begin()
        await delete_amount(first, ref, first_row)
        await other.begin()
        waiting = asyncio.create_task(delete_amount(other, ref, second_row))
        await asyncio.sleep(LOCK_WAIT_SECONDS)  # the other delete now waits on the holding
        await first.commit()
        with pytest.raises(ChangeProblemError, match="last_amount"):
            await waiting
