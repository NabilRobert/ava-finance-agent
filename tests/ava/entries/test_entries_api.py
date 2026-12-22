"""The web's reads and its form (slice 5): listing entries, monthly sums, entries typed in."""

import uuid
from datetime import date

import httpx

from ava.api.entries import first_of_month_back
from ava.content.tables import ledger_entries
from ava.metadata.vocabulary import EntryDirection
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, ava_client, headers
from tests.support.entry_json import EntriesJson

CALLER = {"X-Caller-Key": CALLER_KEY}


async def _add_entry(
    databases: Databases,
    user_id: uuid.UUID,
    on: date,
    amount: int,
    direction: EntryDirection = EntryDirection.SPENDING,
) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name=f"entry {amount}",
                amount_minor=amount,
                currency="IDR",
                occurred_on=on,
                direction=direction,
            )
        )


async def _list(client: httpx.AsyncClient, user_id: uuid.UUID, **filters: str) -> EntriesJson:
    params = {"user_id": str(user_id), **filters}
    return (await client.get("/v1/entries", params=params, headers=CALLER)).json()


async def test_a_person_lists_only_their_entries_newest_first(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    await _add_entry(databases, me, date(2026, 11, 2), 10_000)
    await _add_entry(databases, me, date(2026, 11, 9), 20_000)
    await _add_entry(databases, someone_else, date(2026, 11, 5), 99_000)
    async with ava_client(databases.app) as client:
        listed = await _list(client, me)
    assert [entry["amount_minor"] for entry in listed["entries"]] == [20_000, 10_000]
    assert listed["totals_minor_units"] == {"spending": {"IDR": 30_000}}


async def test_entries_filter_by_direction_and_dates(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _add_entry(databases, me, date(2026, 10, 30), 5_000)
    await _add_entry(databases, me, date(2026, 11, 3), 7_000)
    await _add_entry(databases, me, date(2026, 11, 4), 900_000, EntryDirection.INCOME)
    async with ava_client(databases.app) as client:
        november = await _list(client, me, date_from="2026-11-01", direction="spending")
    assert [entry["amount_minor"] for entry in november["entries"]] == [7_000]


async def test_a_stranger_cannot_list_a_business(databases: Databases) -> None:
    stranger, business_id = await add_person(databases.app), uuid.uuid4()
    await add_person(databases.app, business_id=business_id)
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/entries",
            params={"user_id": str(stranger), "business_id": str(business_id)},
            headers=CALLER,
        )
    assert (response.status_code, response.json()["reason"]) == (403, "not_a_member")


async def test_listing_needs_the_caller_key(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await client.get("/v1/entries", params={"user_id": str(me)})
    assert response.status_code == 401


async def test_monthly_totals_sum_each_month_and_direction(databases: Databases) -> None:
    me = await add_person(databases.app)
    this_month = date.today().replace(day=1)
    await _add_entry(databases, me, this_month, 10_000)
    await _add_entry(databases, me, this_month, 15_000)
    await _add_entry(databases, me, this_month, 50_000, EntryDirection.INCOME)
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/entries/monthly", params={"user_id": str(me), "months": 3}, headers=CALLER
        )
    month = this_month.strftime("%Y-%m")
    assert response.json()["months"] == [
        {"month": month, "direction": "income", "currency": "IDR", "total_minor": 50_000},
        {"month": month, "direction": "spending", "currency": "IDR", "total_minor": 25_000},
    ]


def test_twelve_months_back_starts_eleven_months_before_this_one() -> None:
    assert first_of_month_back(date(2026, 12, 4), 12) == date(2026, 1, 1)
    assert first_of_month_back(date(2026, 1, 15), 2) == date(2025, 12, 1)
    assert first_of_month_back(date(2026, 3, 31), 1) == date(2026, 3, 1)


async def test_an_entry_typed_into_the_form_is_saved_on_confirm(databases: Databases) -> None:
    me = await add_person(databases.app)
    form = {
        "user_id": str(me),
        "transaction_name": "Sewa kios",
        "amount_minor": 1_500_000,
        "direction": "spending",
        "occurred_on": "2026-11-20",
    }
    async with ava_client(databases.app) as client:
        draft = (await client.post("/v1/entries/drafts/form", json=form, headers=headers())).json()
        saved = await client.post(
            f"/v1/entries/drafts/{draft['draft_id']}/confirm",
            json={"user_id": str(me)},
            headers=headers(),
        )
    assert (draft["status"], saved.json()["status"]) == ("draft", "saved")
    assert saved.json()["amount_minor"] == 1_500_000


async def test_the_form_refuses_an_amount_out_of_range(databases: Databases) -> None:
    me = await add_person(databases.app)
    form = {
        "user_id": str(me),
        "transaction_name": "Too much",
        "amount_minor": 0,
        "occurred_on": "2026-11-20",
    }
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/entries/drafts/form", json=form, headers=headers())
    assert response.status_code == 422


async def test_the_form_refuses_a_day_before_1900(databases: Databases) -> None:
    me = await add_person(databases.app)
    form = {
        "user_id": str(me),
        "transaction_name": "Long ago",
        "amount_minor": 1_000,
        "occurred_on": "0001-01-01",
    }
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/entries/drafts/form", json=form, headers=headers())
    assert response.status_code == 422
