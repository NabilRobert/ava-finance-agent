"""The admin's income (D143): approved payments per month, less the undone and the returned,
and the same payments as a CSV."""

import csv
import io
from datetime import UTC, date, datetime

import httpx
import pytest

from ava.agreement import NAMES_SHOWN_FROM_VERSION
from ava.payments.decisions import mark_returned, undo
from ava.payments.income import MonthIncome, income_by_month, income_lines

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    STARTS_ON,
    add_payer,
    add_telegram,
    admin_headers,
    approved,
    paying_ava,
    signed_up,
    with_a_proof,
)

MARCH = datetime(2027, 3, 10, 5, tzinfo=UTC)
APRIL = datetime(2027, 4, 2, 5, tzinfo=UTC)
PATHS = ("/v1/admin/payments/income", "/v1/admin/payments/income.csv")


async def _months(databases: Databases) -> list[MonthIncome]:
    async with databases.app.connect() as connection:
        return income_by_month(await income_lines(connection))


async def _file(client: httpx.AsyncClient) -> list[dict[str, str]]:
    answer = await client.get(PATHS[1], headers=admin_headers())
    assert "attachment" in answer.headers["content-disposition"]
    return list(csv.DictReader(io.StringIO(answer.content.decode("utf-8-sig"))))


async def test_each_month_sums_what_was_approved_in_it(databases: Databases) -> None:
    await approved(databases, await add_payer(databases), MARCH)
    await approved(databases, await add_payer(databases), MARCH, months=3)
    await approved(databases, await add_payer(databases), APRIL)
    assert await _months(databases) == [
        MonthIncome(date(2027, 4, 1), "IDR", 1, 40_000, 0, 0),
        MonthIncome(date(2027, 3, 1), "IDR", 2, 160_000, 0, 0),
    ]


async def test_a_month_turns_at_midnight_in_jakarta(databases: Databases) -> None:
    await approved(databases, await add_payer(databases), datetime(2027, 3, 31, 16, 59, tzinfo=UTC))
    await approved(databases, await add_payer(databases), datetime(2027, 3, 31, 17, tzinfo=UTC))
    assert [month.first_day.month for month in await _months(databases)] == [4, 3]


async def test_only_money_that_stayed_counts(databases: Databases) -> None:
    await signed_up(databases, await add_payer(databases), MARCH)
    await with_a_proof(databases, await add_payer(databases), MARCH)
    undone = await approved(databases, await add_payer(databases), MARCH)
    returned = await approved(databases, await add_payer(databases), MARCH)
    async with databases.app.begin() as connection:
        await undo(connection, undone.request_id, MARCH, STARTS_ON)
        await mark_returned(connection, returned.request_id, APRIL)
    assert await _months(databases) == [MonthIncome(date(2027, 3, 1), "IDR", 0, 0, 1, 40_000)]
    async with paying_ava(databases) as client:
        lines = await _file(client)
    assert [(line["code"], line["returned_on"]) for line in lines] == [
        (returned.code, "2027-04-02")
    ]


async def test_the_file_has_one_line_per_payment(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "=Contoh Orang", NAMES_SHOWN_FROM_VERSION)
    request = await approved(databases, payer, MARCH, months=3)
    async with paying_ava(databases) as client:
        assert await _file(client) == [
            {
                "approved_on": "2027-03-10",
                "code": request.code,
                "tag": payer.user_id.hex[:6],
                "username": "'=contoh_orang",
                "name": "'=Contoh Orang",
                "plan": "pribadi",
                "months": "3",
                "amount": "120000",
                "currency": "IDR",
                "returned_on": "",
                "deleted_on": "",
            }
        ]


async def test_a_name_the_admin_may_not_see_stays_out_of_the_file(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", NAMES_SHOWN_FROM_VERSION - 1)
    await approved(databases, payer, MARCH)
    async with paying_ava(databases) as client:
        [line] = await _file(client)
    assert (line["tag"], line["username"], line["name"]) == (payer.user_id.hex[:6], "", "")


@pytest.mark.parametrize("path", PATHS)
async def test_income_is_the_admins_alone_and_never_cached(databases: Databases, path: str) -> None:
    await approved(databases, await add_payer(databases), MARCH)
    async with paying_ava(databases) as client:
        shown = await client.get(path, headers=admin_headers())
        refused = await client.get(path, headers=headers())
    assert (shown.status_code, refused.status_code) == (200, 401)
    assert "no-store" in shown.headers["cache-control"]
    assert not any(detail in shown.text for detail in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER))
