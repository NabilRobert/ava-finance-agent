"""The admin's income (D143): approved payments per month, less the undone,
and the same payments as a CSV."""

import csv
import io
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from ava.agreement import NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION
from ava.deletion.owners import delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments.activation import activate
from ava.payments.decisions import mark_returned, undo
from ava.payments.income import MonthIncome, income_by_month, income_csv, income_lines

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    STARTS_ON,
    add_payer,
    add_telegram,
    add_yosan_username,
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
        MonthIncome(date(2027, 4, 1), "IDR", 1, 40_000),
        MonthIncome(date(2027, 3, 1), "IDR", 2, 160_000),
    ]


async def test_a_month_turns_at_midnight_in_jakarta(databases: Databases) -> None:
    await approved(databases, await add_payer(databases), datetime(2027, 3, 31, 16, 59, tzinfo=UTC))
    await approved(databases, await add_payer(databases), datetime(2027, 3, 31, 17, tzinfo=UTC))
    assert [month.first_day.month for month in await _months(databases)] == [4, 3]


async def test_only_an_undo_takes_an_approved_payment_out_of_the_income(
    databases: Databases,
) -> None:
    await signed_up(databases, await add_payer(databases), MARCH)
    await with_a_proof(databases, await add_payer(databases), MARCH)
    undone = await approved(databases, await add_payer(databases), MARCH)
    returned = await approved(databases, await add_payer(databases), MARCH)
    returned_and_undone = await approved(databases, await add_payer(databases), MARCH)
    async with databases.app.begin() as connection:
        await undo(connection, undone.request_id, MARCH, STARTS_ON)
        await mark_returned(connection, returned.request_id, APRIL)
        await mark_returned(connection, returned_and_undone.request_id, APRIL)
        await undo(connection, returned_and_undone.request_id, APRIL, STARTS_ON)
    assert await _months(databases) == [MonthIncome(date(2027, 3, 1), "IDR", 1, 40_000)]
    async with paying_ava(databases) as client:
        lines = await _file(client)
    assert [line["returned_on"] for line in lines] == ["2027-04-02"]


async def test_a_kept_payment_with_an_extra_one_sent_back_stays_in_the_income(
    databases: Databases,
) -> None:
    # Bug 189: transferred twice for one request, one transfer sent back, the plan kept.
    request = await approved(databases, await add_payer(databases), MARCH)
    async with databases.app.begin() as connection:
        await mark_returned(connection, request.request_id, MARCH)
    [month] = await _months(databases)
    assert (month.payments, month.amount_minor) == (1, 40_000)


async def test_the_file_has_one_line_per_payment(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "=Contoh Orang", USERNAMES_SHOWN_FROM_VERSION)
    await add_yosan_username(databases, payer.user_id, "contoh.yosan")
    await approved(databases, payer, MARCH, months=3)
    # Approved, not yet switched on: the code still works, so its cell is empty (bug 183).
    async with paying_ava(databases) as client:
        assert await _file(client) == [
            {
                "approved_on": "2027-03-10",
                "code": "",
                "tag": payer.user_id.hex[:6],
                "yosan_username": "contoh.yosan",
                "name": "'=Contoh Orang",
                "telegram_username": "'=contoh_orang",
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
    await add_yosan_username(databases, payer.user_id, "contoh.yosan")
    await approved(databases, payer, MARCH)
    async with paying_ava(databases) as client:
        [line] = await _file(client)
    assert line["tag"] == payer.user_id.hex[:6]
    assert (line["yosan_username"], line["name"], line["telegram_username"]) == ("", "", "")


@pytest.mark.parametrize("path", PATHS)
async def test_income_is_the_admins_alone_and_never_cached(databases: Databases, path: str) -> None:
    await approved(databases, await add_payer(databases), MARCH)
    async with paying_ava(databases) as client:
        shown = await client.get(path, headers=admin_headers())
        refused = await client.get(path, headers=headers())
    assert (shown.status_code, refused.status_code) == (200, 401)
    assert "no-store" in shown.headers["cache-control"]
    assert not any(detail in shown.text for detail in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER))


async def _codes_in_file(databases: Databases) -> list[str | None]:
    async with databases.app.connect() as connection:
        return [line.code for line in await income_lines(connection)]


async def test_a_payment_approved_and_not_switched_on_has_no_code_in_the_file(
    databases: Databases,
) -> None:
    request = await approved(databases, await add_payer(databases), MARCH)
    async with databases.app.connect() as connection:
        file = income_csv(await income_lines(connection))
    assert request.code is not None and request.code not in file  # bug 183: it still works
    assert await _codes_in_file(databases) == [None]


async def test_a_switched_on_payment_shows_its_code_in_the_file(databases: Databases) -> None:
    payer = await add_payer(databases)
    request = await approved(databases, payer, MARCH)
    async with databases.app.begin() as connection:
        await activate(connection, payer.user_id, request.code, MARCH, STARTS_ON)
    assert await _codes_in_file(databases) == [request.code]


async def test_a_deleted_payers_payment_keeps_its_code_in_the_file(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await add_payer(databases)
    request = await approved(databases, payer, MARCH)  # never switched on, then deleted
    owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
    await delete_owner_now(databases.owner, owner, APRIL, FileStore(tmp_path))
    assert await _codes_in_file(databases) == [request.code]  # gone with its request
