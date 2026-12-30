"""The admin's Menunggu, Berakhir minggu ini and Riwayat (D132): who is where, what the
search finds, and whose name it may show."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from ava.agreement import USERNAMES_SHOWN_FROM_VERSION
from ava.deletion.owners import request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments import admin_list
from ava.payments.activation import activate
from ava.payments.admin_filters import PaymentQuery, PaymentView
from ava.payments.admin_list import PaymentItem, list_payments
from ava.payments.decisions import approve
from ava.payments.setup import PaymentsSetup
from ava.payments.vocabulary import RequestState
from ava.people.shown_names import ShownName

from ...conftest import Databases
from ...support.ava_client import admin_headers
from ...support.payments import (
    FAKE_ACCOUNT,
    FAKE_NUMBER,
    STARTS_ON,
    Payer,
    add_payer,
    add_telegram,
    add_whatsapp,
    add_yosan_username,
    approved,
    bring_to,
    days_later,
    paying_ava,
    signed_up,
    with_a_proof,
)

NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)
NAMES_SHOWN, NAMES_HIDDEN = 9, 4  # agreement versions, either side of D48


async def _listed(
    databases: Databases, view: PaymentView, at: datetime = NOW, search: str = ""
) -> list[PaymentItem]:
    async with databases.app.begin() as connection:
        page = await list_payments(connection, PaymentQuery(view, search), at, STARTS_ON)
    return page.items


async def _people(
    databases: Databases, view: PaymentView, at: datetime = NOW, search: str = ""
) -> set[uuid.UUID]:
    return {item.request.user_id for item in await _listed(databases, view, at, search)}


async def _active(databases: Databases, at: datetime) -> Payer:
    payer = await add_payer(databases)
    await approved(databases, payer, at)
    async with databases.app.begin() as connection:
        await activate(connection, payer.user_id, None, at, STARTS_ON)
    return payer


async def test_only_a_sent_proof_waits_and_all_lists_everyone(
    databases: Databases,
) -> None:
    no_proof, waiting, done = [await add_payer(databases) for _ in range(3)]
    await signed_up(databases, no_proof, NOW)
    await with_a_proof(databases, waiting, NOW)
    await approved(databases, done, NOW)
    assert await _people(databases, "waiting") == {waiting.user_id}
    everyone = {payer.user_id for payer in (no_proof, waiting, done)}
    assert await _people(databases, "all") == everyone


async def test_the_admins_list_never_holds_a_code(databases: Databases) -> None:
    payer = await add_payer(databases)
    code = (await approved(databases, payer, datetime.now(UTC))).code
    async with paying_ava(databases) as client:
        found = await client.get(
            "/v1/admin/payments", params={"view": "all", "q": code}, headers=admin_headers()
        )
    [item] = found.json()["items"]
    assert (item["request"]["state"], item["request"]["code"]) == ("approved", None)


async def test_a_plan_still_to_come_says_its_first_day(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        now_on = await bring_to(client, payer, RequestState.ACTIVE)
        await bring_to(client, payer, RequestState.ACTIVE)  # renewed at once
        params = {"view": "all"}
        page = await client.get("/v1/admin/payments", params=params, headers=admin_headers())
    renewal = page.json()["items"][0]
    day_after = date.fromisoformat(str(now_on["active_until"])) + timedelta(days=1)
    assert (renewal["standing"], renewal["request"]["starts_by"]) == ("upcoming", None)
    assert renewal["request"]["first_day"] == day_after.isoformat()


async def test_the_list_says_when_the_plan_would_end_exactly_as_approving_does(
    databases: Databases,
) -> None:
    newcomer, renewing = await add_payer(databases), await _active(databases, NOW)
    for payer in (newcomer, renewing):
        request = await with_a_proof(databases, payer, NOW, months=3)
        [item] = await _listed(databases, "waiting")  # the one before it is approved by now
        async with databases.app.begin() as connection:
            done = await approve(connection, request.request_id, NOW, STARTS_ON)
        assert item.ends_on_if_approved == done.request.last_day


async def test_a_closed_request_has_no_end_to_promise(databases: Databases) -> None:
    await _active(databases, NOW)
    [item] = await _listed(databases, "all")
    assert item.ends_on_if_approved is None


async def test_the_list_shows_an_automatic_start_as_active(databases: Databases) -> None:
    payer = await add_payer(databases)
    await approved(databases, payer, NOW)
    (before,) = await _listed(databases, "all")
    (after,) = await _listed(databases, "all", days_later(NOW, 3))
    # Pribadi both times: since D160 there is no other plan to be on in between.
    assert (before.request.state, before.plan_now) == ("approved", "pribadi")
    assert (after.request.state, after.plan_now) == ("active", "pribadi")


@pytest.mark.parametrize("search", ["contoh", "ORANG", "@contoh_orang", "Yosan.Ku", "tag", "code"])
async def test_the_search_finds_a_name_a_username_a_tag_or_a_code(
    databases: Databases, search: str
) -> None:
    payer, other = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", USERNAMES_SHOWN_FROM_VERSION)
    await add_yosan_username(databases, payer.user_id, "yosan.ku")
    await add_telegram(databases, other.user_id, "Lain Lagi", NAMES_SHOWN)
    code = (await approved(databases, payer, NOW)).code or ""
    await approved(databases, other, NOW)
    typed = {"tag": payer.user_id.hex[:6].upper(), "code": code}.get(search, search)
    assert await _people(databases, "all", search=typed) == {payer.user_id}


async def test_a_name_the_admin_may_not_see_is_neither_shown_nor_found(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", NAMES_HIDDEN)
    await with_a_proof(databases, payer, NOW)
    (item,) = await _listed(databases, "waiting")
    assert item.payer == ShownName(payer.user_id.hex[:6], None, None, None)
    assert await _people(databases, "waiting", search="Contoh") == set()


async def test_a_yosan_username_shows_and_is_found_only_from_the_agreement_that_says_so(
    databases: Databases,
) -> None:
    newer, older = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, newer.user_id, "Satu", USERNAMES_SHOWN_FROM_VERSION)
    await add_telegram(databases, older.user_id, "Dua", USERNAMES_SHOWN_FROM_VERSION - 1)
    for payer, username in ((newer, "yosan.satu"), (older, "yosan.dua")):
        await add_yosan_username(databases, payer.user_id, username)
        await with_a_proof(databases, payer, NOW)
    shown = {item.payer.yosan_username for item in await _listed(databases, "waiting")}
    assert shown == {"yosan.satu", None}
    assert await _people(databases, "waiting", search="yosan.") == {newer.user_id}


@pytest.mark.parametrize("search", ["%", "_", "\\"])
async def test_a_wildcard_is_searched_as_typed(databases: Databases, search: str) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh", NAMES_SHOWN)
    await with_a_proof(databases, payer, NOW)
    assert await _people(databases, "waiting", search=search) == set()


async def test_the_channel_says_where_the_person_can_be_answered(databases: Databases) -> None:
    telegram, whatsapp, web = [await add_payer(databases) for _ in range(3)]
    await add_telegram(databases, telegram.user_id, "Contoh", NAMES_SHOWN)
    await add_whatsapp(databases, whatsapp.user_id)
    for payer in (telegram, whatsapp, web):
        await with_a_proof(databases, payer, NOW)
    channels = {item.request.user_id: item.channel for item in await _listed(databases, "waiting")}
    assert channels == {
        telegram.user_id: "telegram",
        whatsapp.user_id: "whatsapp",
        web.user_id: "web",
    }


async def test_someone_who_asked_to_be_deleted_is_in_no_list(databases: Databases) -> None:
    payer = await add_payer(databases)
    await with_a_proof(databases, payer, NOW)
    async with databases.app.begin() as connection:
        await request_deletion(connection, Owner(kind=OwnerKind.USER, owner_id=payer.user_id), NOW)
    assert await _people(databases, "waiting") == set()


async def test_older_pages_follow_without_a_gap_or_a_repeat(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin_list, "PAGE_SIZE", 2)
    for minutes in (0, 1, 1, 2, 3):  # two at the same moment
        await with_a_proof(databases, await add_payer(databases), NOW + timedelta(minutes=minutes))
    seen: list[str] = []
    async with paying_ava(databases) as client:
        before, pages = "", 0
        while before is not None:
            params = {"before": before} if before else {}
            page = (
                await client.get("/v1/admin/payments", params=params, headers=admin_headers())
            ).json()
            seen += [item["request"]["request_id"] for item in page["items"]]
            before, pages = page["next"], pages + 1
    assert (len(seen), len(set(seen)), pages) == (5, 5, 3)


@pytest.mark.parametrize("starts_on", [None, date(2999, 1, 1)])
async def test_the_admin_can_check_the_bank_details_before_plans_start(
    databases: Databases, starts_on: date | None
) -> None:
    async with paying_ava(databases, PaymentsSetup(starts_on, FAKE_ACCOUNT)) as client:
        response = await client.get("/v1/admin/payments", headers=admin_headers())
    assert response.json()["pay_to"]["number"] == FAKE_NUMBER
    assert response.headers["cache-control"] == "private, no-store"
