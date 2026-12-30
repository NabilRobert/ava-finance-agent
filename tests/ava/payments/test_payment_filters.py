"""What narrows the admin's Pembayaran list (D132): a status, a moment, a channel, alone and
together, and what each item says about its paid days."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from ava.payments import admin_list
from ava.payments.activation import activate
from ava.payments.admin_filters import (
    PaymentChannel,
    PaymentQuery,
    PaymentStanding,
    PaymentStatus,
    PaymentWhen,
)
from ava.payments.admin_list import list_payments
from ava.payments.decisions import reject, undo
from ava.payments.requests import cancel

from ...conftest import Databases
from ...support.ava_client import admin_headers
from ...support.payments import (
    STARTS_ON,
    Payer,
    add_payer,
    add_telegram,
    add_whatsapp,
    approved,
    paying_ava,
    signed_up,
    with_a_proof,
)

# Paid for one month from 10 March to 9 April 2027.
BOUGHT = datetime(2027, 3, 10, 5, tzinfo=UTC)
LAST_DAY = date(2027, 4, 9)
NAMES_SHOWN = 9  # an agreement version that shows names (D48)


def _noon_on(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 5, tzinfo=UTC)  # in Jakarta


async def _plan_bought(databases: Databases, payer: Payer, at: datetime) -> None:
    """A month paid for and on: from that day, or after the days they already have."""
    await approved(databases, payer, at)
    async with databases.app.begin() as connection:
        await activate(connection, payer.user_id, None, at, STARTS_ON)


async def _payer_with_a_plan(databases: Databases, at: datetime = BOUGHT) -> Payer:
    payer = await add_payer(databases)
    await _plan_bought(databases, payer, at)
    return payer


async def _found(
    databases: Databases,
    at: datetime,
    status: PaymentStatus | None = None,
    when: PaymentWhen | None = None,
    channel: PaymentChannel | None = None,
    search: str = "",
) -> list[tuple[uuid.UUID, PaymentStanding | None]]:
    """Whose requests the choice finds, newest first, and how each stands."""
    query = PaymentQuery("all", search, None, status, when, channel)
    async with databases.app.begin() as connection:
        page = await list_payments(connection, query, at, STARTS_ON)
    return [(item.request.user_id, item.standing) for item in page.items]


async def test_each_status_finds_its_own_requests(databases: Databases) -> None:
    statuses: tuple[PaymentStatus, ...] = (
        "waiting_payment",
        "proof_sent",
        "rejected",
        "approved",
        "active",
    )
    payers = {status: await add_payer(databases) for status in statuses}
    await signed_up(databases, payers["waiting_payment"], BOUGHT)
    await with_a_proof(databases, payers["proof_sent"], BOUGHT)
    refused = await with_a_proof(databases, payers["rejected"], BOUGHT)
    await approved(databases, payers["approved"], BOUGHT)
    await _plan_bought(databases, payers["active"], BOUGHT)
    async with databases.app.begin() as connection:
        await reject(connection, refused.request_id, "Fotonya buram", BOUGHT, STARTS_ON)
    for status in statuses:
        standing = "active" if status == "active" else None
        assert await _found(databases, BOUGHT, status) == [(payers[status].user_id, standing)]
    assert await _found(databases, BOUGHT, "inactive") == []
    assert len(await _found(databases, BOUGHT)) == len(statuses)


async def test_a_cancelled_and_an_undone_request_are_inactive(databases: Databases) -> None:
    cancelled, undone = await add_payer(databases), await add_payer(databases)
    await signed_up(databases, cancelled, BOUGHT)
    request = await approved(databases, undone, BOUGHT)
    async with databases.app.begin() as connection:
        await cancel(connection, cancelled.user_id, BOUGHT)
        await undo(connection, request.request_id, BOUGHT, STARTS_ON)
    found = await _found(databases, BOUGHT, "inactive")
    assert set(found) == {(cancelled.user_id, None), (undone.user_id, None)}


@pytest.mark.parametrize(
    ("day", "status", "standing"),
    [
        (date(2027, 3, 10), "active", "active"),
        (LAST_DAY, "active", "active"),
        (LAST_DAY + timedelta(days=1), "inactive", "ended"),
    ],
)
async def test_a_plan_is_active_from_its_first_day_to_its_last(
    databases: Databases, day: date, status: PaymentStatus, standing: PaymentStanding
) -> None:
    payer = await _payer_with_a_plan(databases)
    other: PaymentStatus = "inactive" if status == "active" else "active"
    assert await _found(databases, _noon_on(day), status) == [(payer.user_id, standing)]
    assert await _found(databases, _noon_on(day), other) == []


async def test_a_renewal_still_to_come_is_neither_active_nor_inactive(
    databases: Databases,
) -> None:
    payer = await _payer_with_a_plan(databases)
    # The second month is switched on by its code while the first still runs.
    await _plan_bought(databases, payer, BOUGHT + timedelta(days=1))
    today = _noon_on(date(2027, 3, 12))
    person = payer.user_id
    assert await _found(databases, today) == [(person, "upcoming"), (person, "active")]
    assert await _found(databases, today, "active") == [(person, "active")]
    assert await _found(databases, today, "inactive") == []


async def test_a_month_already_renewed_is_over_but_not_inactive(databases: Databases) -> None:
    payer = await _payer_with_a_plan(databases)
    await _plan_bought(databases, payer, BOUGHT + timedelta(days=1))
    in_the_second = _noon_on(LAST_DAY + timedelta(days=1))
    person = payer.user_id
    assert await _found(databases, in_the_second) == [(person, "active"), (person, "ended")]
    assert await _found(databases, in_the_second, "inactive") == []


@pytest.mark.parametrize(
    ("when", "day", "is_found"),
    [
        ("begun", date(2027, 3, 10), True),
        ("begun", date(2027, 3, 16), True),
        ("begun", date(2027, 3, 17), False),
        ("ends_week", date(2027, 4, 1), False),
        ("ends_week", date(2027, 4, 2), True),
        ("ends_week", LAST_DAY, True),
        ("ends_week", date(2027, 4, 10), False),
        ("ends_month", date(2027, 3, 31), False),
        ("ends_month", date(2027, 4, 1), True),
        ("ends_month", date(2027, 4, 30), True),  # days already past count too
        ("ends_month", date(2027, 5, 1), False),
        ("ends_month", date(2028, 4, 9), False),  # the same month of another year
    ],
)
async def test_each_moment_holds_to_its_first_and_last_day(
    databases: Databases, when: PaymentWhen, day: date, is_found: bool
) -> None:
    payer = await _payer_with_a_plan(databases)
    found = [person for person, _ in await _found(databases, _noon_on(day), when=when)]
    assert found == ([payer.user_id] if is_found else [])


@pytest.mark.parametrize("when", ["ends_week", "ends_month"])
async def test_someone_who_renewed_is_not_ending(databases: Databases, when: PaymentWhen) -> None:
    payer = await _payer_with_a_plan(databases)
    await _plan_bought(databases, payer, BOUGHT + timedelta(days=1))
    assert await _found(databases, _noon_on(LAST_DAY), when=when) == []


async def test_the_month_turns_at_the_admins_midnight(databases: Databases) -> None:
    await _payer_with_a_plan(databases)
    midnight = datetime(2027, 3, 31, 17, tzinfo=UTC)  # 1 April in Jakarta
    before = await _found(databases, midnight - timedelta(minutes=1), when="ends_month")
    assert (len(before), len(await _found(databases, midnight, when="ends_month"))) == (0, 1)


async def test_a_renewal_begins_on_its_own_first_day(databases: Databases) -> None:
    payer = await _payer_with_a_plan(databases)
    await _plan_bought(databases, payer, BOUGHT + timedelta(days=1))
    first_day = LAST_DAY + timedelta(days=1)
    assert await _found(databases, _noon_on(LAST_DAY), when="begun") == []
    assert await _found(databases, _noon_on(first_day), when="begun") == [(payer.user_id, "active")]


async def test_a_plan_has_not_begun_before_the_persons_own_day_comes(databases: Databases) -> None:
    payer = await add_payer(databases, zone="Europe/London")
    await approved(databases, payer, BOUGHT)  # starts by itself on 13 March
    in_jakarta_first = datetime(2027, 3, 12, 18, tzinfo=UTC)  # the 13th there, the 12th in London
    assert await _found(databases, in_jakarta_first, when="begun") == []
    a_day_on = in_jakarta_first + timedelta(days=1)
    assert await _found(databases, a_day_on, when="begun") == [(payer.user_id, "active")]


async def test_each_channel_finds_who_is_answered_there(databases: Databases) -> None:
    channels: tuple[PaymentChannel, ...] = ("telegram", "whatsapp", "web")
    payers = {channel: await _payer_with_a_plan(databases) for channel in channels}
    await add_telegram(databases, payers["telegram"].user_id, "Contoh", NAMES_SHOWN)
    await add_whatsapp(databases, payers["telegram"].user_id)  # on both: Telegram answers
    await add_whatsapp(databases, payers["whatsapp"].user_id)
    for channel in channels:
        found = await _found(databases, BOUGHT, channel=channel)
        assert found == [(payers[channel].user_id, "active")]


async def test_filters_and_the_search_must_all_hold(databases: Databases) -> None:
    wanted, other_name, not_begun = [await add_payer(databases) for _ in range(3)]
    names = {wanted: "Contoh Satu", other_name: "Lain Lagi", not_begun: "Contoh Dua"}
    for payer, name in names.items():
        await add_telegram(databases, payer.user_id, name, NAMES_SHOWN)
    ten_days_on = BOUGHT + timedelta(days=10)
    await _plan_bought(databases, not_begun, BOUGHT)  # begun too long ago
    for payer in (wanted, other_name):
        await _plan_bought(databases, payer, ten_days_on)
    both = await _found(databases, ten_days_on, "active", "begun")
    searched = await _found(databases, ten_days_on, "active", "begun", search="contoh")
    assert {person for person, _ in both} == {wanted.user_id, other_name.user_id}
    assert searched == [(wanted.user_id, "active")]


async def test_page_two_of_a_filtered_list_goes_on_where_page_one_ended(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin_list, "PAGE_SIZE", 2)
    active: list[str] = []
    for minutes in range(3):  # each followed by one the filter leaves out
        at = datetime.now(UTC) + timedelta(minutes=minutes - 10)
        active.insert(0, str((await _payer_with_a_plan(databases, at)).user_id.hex[:6]))
        await signed_up(databases, await add_payer(databases), at)
    params = {"view": "all", "status": "active"}
    async with paying_ava(databases) as client:
        first = await client.get("/v1/admin/payments", params=params, headers=admin_headers())
        params["before"] = first.json()["next"]
        second = await client.get("/v1/admin/payments", params=params, headers=admin_headers())
    tags = [[item["tag"] for item in page.json()["items"]] for page in (first, second)]
    assert (tags, second.json()["next"]) == ([active[:2], active[2:]], None)
    assert first.json()["items"][0]["standing"] == "active"


@pytest.mark.parametrize(
    "params",
    [
        {"status": "active"},
        {"view": "waiting", "when": "begun"},
        {"view": "all", "status": "paid"},
        {"view": "all", "channel": "email"},
    ],
)
async def test_a_choice_the_list_doesnt_have_is_refused(
    databases: Databases, params: dict[str, str]
) -> None:
    async with paying_ava(databases) as client:
        response = await client.get("/v1/admin/payments", params=params, headers=admin_headers())
    assert response.status_code == 422


async def test_the_waiting_list_can_be_narrowed_to_a_channel(databases: Databases) -> None:
    on_whatsapp, on_the_web = await add_payer(databases), await add_payer(databases)
    await add_whatsapp(databases, on_whatsapp.user_id)
    for payer in (on_whatsapp, on_the_web):
        await with_a_proof(databases, payer, BOUGHT)
    query = PaymentQuery("waiting", channel="whatsapp")
    async with databases.app.begin() as connection:
        page = await list_payments(connection, query, BOUGHT, STARTS_ON)
    assert [item.request.user_id for item in page.items] == [on_whatsapp.user_id]
