"""The contact number a payer gives (D153): needed to sign up, changed at any time, removed
only while no paid plan needs it, seen by its person and the admin. Every number is made up."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from ava.content.contact_tables import contact_numbers
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.payments.admin_filters import PaymentQuery
from ava.payments.admin_list import list_payments
from ava.payments.contact_number import contact_number_of, remove_number, save_number
from ava.payments.requests import sign_up
from ava.payments.setup import PaymentsSetup
from ava.plans.catalog import PlanName
from ava.plans.plan_on import GRACE, plan_on

from ...conftest import Databases
from ...support.ava_client import admin_headers, headers
from ...support.payments import (
    FAKE_ACCOUNT,
    FAKE_CONTACT,
    STARTS_ON,
    Payer,
    add_payer,
    add_whatsapp,
    approved,
    paying_ava,
    post_sign_up,
    request_states,
    set_contact_number,
    signed_up,
)

NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)
LOCK_WAIT_SECONDS = 0.3  # long enough to finish, had it not waited
OTHER_TYPED, OTHER = "0812-0000-0002", "+6281200000002"
AFTER_THE_GRACE = timedelta(days=60)  # a month's plan and the days after it are over


def _path(payer: Payer) -> str:
    return f"/v1/people/{payer.user_id}/contact-number"


async def _save(client: httpx.AsyncClient, payer: Payer, typed: str) -> httpx.Response:
    return await client.put(_path(payer), json={"number": typed}, headers=headers())


async def _mine(client: httpx.AsyncClient, payer: Payer) -> tuple[str | None, str | None, bool]:
    mine = (await client.get(payer.path, headers=headers())).json()
    return mine["contact_number"], mine["suggested_number"], mine["can_remove_number"]


async def _whatsapp_gave(databases: Databases, payer: Payer, phone: str | None) -> None:
    await add_whatsapp(databases, payer.user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(whatsapp_accounts)
            .where(whatsapp_accounts.c.user_id == payer.user_id)
            .values(phone=phone)
        )


async def _can_remove(databases: Databases, payer: Payer, at: datetime) -> bool:
    async with databases.app.begin() as connection:
        return (await contact_number_of(connection, payer.user_id, at, STARTS_ON)).can_remove


async def _kept(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(contact_numbers)) or 0


async def test_a_sign_up_without_a_number_is_refused_and_makes_nothing(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await set_contact_number(databases, payer.user_id, None)
    async with paying_ava(databases) as client:
        refused = await post_sign_up(client, payer)
        assert (await _save(client, payer, OTHER_TYPED)).json() == {
            "number": OTHER,
            "problem": None,
        }
        opened = await post_sign_up(client, payer)
    assert (refused.status_code, refused.json()["reason"]) == (409, "needs_contact_number")
    assert opened.status_code == 201
    assert len(await request_states(databases, payer)) == 1


async def test_someone_who_signed_up_before_it_was_asked_hears_their_request_is_open(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await signed_up(databases, payer, datetime.now(UTC))
    await set_contact_number(databases, payer.user_id, None)
    async with paying_ava(databases) as client:
        refused = await post_sign_up(client, payer)
    assert refused.json()["reason"] == "already_open"


async def test_a_bad_number_says_why_and_the_old_one_stays(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        answer = await _save(client, payer, "812 0000 0002")
        assert (await _mine(client, payer))[0] == FAKE_CONTACT
    assert answer.json() == {"number": FAKE_CONTACT, "problem": "no_country"}


async def test_whatsapps_number_is_offered_and_never_saved_by_itself(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await set_contact_number(databases, payer.user_id, None)
    await _whatsapp_gave(databases, payer, "6281200000002")
    async with paying_ava(databases) as client:
        assert await _mine(client, payer) == (None, OTHER, False)
        assert await _kept(databases) == 0
        await _save(client, payer, FAKE_CONTACT)
        assert await _mine(client, payer) == (FAKE_CONTACT, None, True)


async def test_a_whatsapp_without_a_number_offers_none(databases: Databases) -> None:
    payer = await add_payer(databases)
    await set_contact_number(databases, payer.user_id, None)
    await _whatsapp_gave(databases, payer, None)
    async with paying_ava(databases) as client:
        assert await _mine(client, payer) == (None, None, False)


async def test_it_can_be_changed_but_not_removed_while_a_request_is_open(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        await _save(client, payer, OTHER_TYPED)
        kept = await client.delete(_path(payer), headers=headers())
        assert await _mine(client, payer) == (OTHER, None, False)
        await client.delete(payer.path, headers=headers())  # the request is cancelled
        removed = await client.delete(_path(payer), headers=headers())
        assert await _mine(client, payer) == (None, None, False)
    assert (kept.status_code, kept.json()["reason"]) == (409, "still_paying")
    assert (removed.status_code, removed.json()["number"]) == (200, None)


async def test_it_can_be_removed_once_the_paid_plan_and_its_grace_are_over(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await approved(databases, payer, NOW)
    later = NOW + AFTER_THE_GRACE
    assert not await _can_remove(databases, payer, NOW + timedelta(days=5))
    assert await _can_remove(databases, payer, later)
    async with databases.app.begin() as connection:
        assert not await remove_number(connection, payer.user_id, NOW, STARTS_ON)
        assert await remove_number(connection, payer.user_id, later, STARTS_ON)
    assert await _kept(databases) == 0


async def test_it_stays_through_the_grace_after_a_paid_plan(databases: Databases) -> None:
    payer = await add_payer(databases)
    last_paid = (await approved(databases, payer, NOW)).last_day
    assert last_paid is not None
    last_noon = datetime.combine(last_paid, NOW.timetz())
    assert not await _can_remove(databases, payer, last_noon + GRACE)
    assert await _can_remove(databases, payer, last_noon + GRACE + timedelta(days=1))


async def test_someone_who_never_paid_may_remove_it_in_the_grace_after_the_free_month(
    databases: Databases,
) -> None:
    payer = await add_payer(databases, joined=NOW)
    async with databases.app.begin() as connection:
        free_month = await plan_on(connection, payer.user_id, NOW, STARTS_ON)
        assert free_month is not None and free_month.ends_on is not None
        in_the_grace = datetime.combine(free_month.ends_on, NOW.timetz()) + GRACE
        plan = await plan_on(connection, payer.user_id, in_the_grace, STARTS_ON)
        assert plan is not None and plan.reason == "grace"
        assert await remove_number(connection, payer.user_id, in_the_grace, STARTS_ON)
    assert await _kept(databases) == 0


async def test_another_person_never_gets_it(databases: Databases) -> None:
    payer, other = await add_payer(databases), await add_payer(databases)
    await set_contact_number(databases, other.user_id, None)
    async with paying_ava(databases) as client:
        await _save(client, payer, OTHER_TYPED)
        assert await _mine(client, other) == (None, None, False)
        no_key = [
            await client.put(_path(payer), json={"number": OTHER_TYPED}),
            await client.delete(_path(payer)),
        ]
    assert [answer.status_code for answer in no_key] == [401, 401]


async def test_only_the_admins_list_shows_it_and_no_search_finds_it(
    databases: Databases,
) -> None:
    payer, silent = await add_payer(databases), await add_payer(databases)
    for person in (payer, silent):
        await signed_up(databases, person, datetime.now(UTC))
    await set_contact_number(databases, silent.user_id, None)
    async with paying_ava(databases) as client:
        listed = await client.get(
            "/v1/admin/payments", params={"view": "all"}, headers=admin_headers()
        )
    numbers = {
        item["request"]["request_id"]: item["contact_number"] for item in listed.json()["items"]
    }
    assert sorted(numbers.values(), key=str) == [FAKE_CONTACT, None]
    async with databases.app.begin() as connection:
        for search in (FAKE_CONTACT, FAKE_CONTACT.removeprefix("+"), "1200000001"):
            query = PaymentQuery("all", search)
            found = await list_payments(connection, query, datetime.now(UTC), STARTS_ON)
            assert found.items == []


async def test_it_goes_with_the_person(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(users.delete().where(users.c.user_id == payer.user_id))
    assert await _kept(databases) == 0


@pytest.mark.parametrize("starts_on", [None, date(2999, 1, 1)])
async def test_nobody_is_asked_while_plans_are_off(
    databases: Databases, starts_on: date | None
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, PaymentsSetup(starts_on, FAKE_ACCOUNT)) as client:
        saved = await _save(client, payer, OTHER_TYPED)
        removed = await client.delete(_path(payer), headers=headers())
    assert (saved.status_code, removed.status_code) == (404, 200)


async def test_no_log_line_and_no_printed_object_holds_a_number(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await _save(client, payer, OTHER_TYPED)
        await _save(client, payer, "812 0000 0003")
        await post_sign_up(client, payer)
        await client.get("/v1/admin/payments", params={"view": "all"}, headers=admin_headers())
    async with databases.app.begin() as connection:
        printed = [
            repr(await contact_number_of(connection, payer.user_id, NOW, STARTS_ON)),
            repr(await save_number(connection, payer.user_id, OTHER_TYPED, NOW)),
            repr(await list_payments(connection, PaymentQuery("all", ""), NOW, STARTS_ON)),
        ]
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("ava")]
    for text in (*ours, *printed):
        assert "81200000002" not in text and "0000-0002" not in text and "0000 0003" not in text


async def test_removing_waits_for_a_sign_up_going_on_and_is_then_refused(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)

    async def remove() -> bool:
        async with databases.app.begin() as connection:
            return await remove_number(connection, payer.user_id, datetime.now(UTC), STARTS_ON)

    async with databases.app.begin() as connection:
        choice = (PlanName.PRIBADI, 1)
        await sign_up(connection, payer.user_id, choice, datetime.now(UTC), can_pay=True)
        removing = asyncio.create_task(remove())
        done, _ = await asyncio.wait({removing}, timeout=LOCK_WAIT_SECONDS)
        assert not done  # the sign-up isn't saved yet, so it can't know
    assert await removing is False
    assert await _kept(databases) == 1
