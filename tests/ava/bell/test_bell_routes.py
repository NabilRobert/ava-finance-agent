"""The bell's routes (D142): the newest notices and the unread count; opening the panel marks
read only what it showed; the admin's proof notice names the payer by the Pembayaran rule;
it works while plans are off, for the announcements before the start."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import TypedDict

import httpx
from sqlalchemy import update

from ava.agreement import NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION
from ava.bell.kinds import NoticeKind, NoticeValues
from ava.bell.person_notices import add_notice
from ava.bell.reading import BELL_ITEMS
from ava.content.bell_tables import person_notices
from ava.content.tables import users
from ava.deletion.owners import request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments.setup import PaymentsSetup

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import add_payer, add_telegram, paying_ava, signed_up


class PayerShown(TypedDict):
    tag: str
    yosan_username: str | None
    display_name: str | None
    telegram_username: str | None


class NoticeShown(TypedDict):
    kind: str
    values: dict[str, object]
    is_read: bool
    payer: PayerShown | None


class BellShown(TypedDict):
    notices: list[NoticeShown]
    unread: int


def _path(user_id: uuid.UUID, rest: str = "") -> str:
    return f"/v1/people/{user_id}/bell{rest}"


async def _add(
    databases: Databases, user_id: uuid.UUID, kind: NoticeKind, values: NoticeValues, at: datetime
) -> uuid.UUID:
    async with databases.app.begin() as connection:
        notice_id = await add_notice(connection, user_id, kind, values)
        assert notice_id is not None
        await connection.execute(
            update(person_notices)
            .where(person_notices.c.notice_id == notice_id)
            .values(created_at=at)
        )
    return notice_id


async def _bell(ava: httpx.AsyncClient, user_id: uuid.UUID) -> BellShown:
    response = await ava.get(_path(user_id), headers=headers())
    assert response.status_code == 200, response.text
    shown: BellShown = response.json()
    return shown


async def test_the_bell_lists_notices_newest_first_with_their_values(databases: Databases) -> None:
    payer = await add_payer(databases)
    now = datetime.now(UTC)
    await _add(
        databases,
        payer.user_id,
        NoticeKind.PLAN_ENDS_SOON,
        {"ends_on": "2027-01-31"},
        now - timedelta(hours=1),
    )
    await _add(databases, payer.user_id, NoticeKind.PAYMENT_APPROVED, {"months": 3}, now)
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, payer.user_id)
    notices = shown["notices"]
    assert [(each["kind"], each["values"]) for each in notices] == [
        ("payment_approved", {"months": 3}),
        ("plan_ends_soon", {"ends_on": "2027-01-31"}),
    ]
    assert shown["unread"] == 2


async def test_the_unread_count_includes_notices_older_than_the_list(databases: Databases) -> None:
    payer = await add_payer(databases)
    start = datetime.now(UTC) - timedelta(days=1)
    for minute in range(BELL_ITEMS + 2):
        at = start + timedelta(minutes=minute)
        await _add(databases, payer.user_id, NoticeKind.PLAN_DELETION_SOON, {}, at)
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, payer.user_id)
    assert (len(shown["notices"]), shown["unread"]) == (BELL_ITEMS, BELL_ITEMS + 2)


async def test_seen_marks_read_only_up_to_what_the_panel_showed(databases: Databases) -> None:
    payer = await add_payer(databases)
    now = datetime.now(UTC)
    shown_at = now - timedelta(minutes=5)
    await _add(databases, payer.user_id, NoticeKind.PLAN_ENDS_SOON, {}, shown_at)
    await _add(databases, payer.user_id, NoticeKind.PLAN_ENDS_TODAY, {}, now)  # after the load
    async with paying_ava(databases) as ava:
        body = {"up_to": shown_at.isoformat()}
        marked = await ava.post(_path(payer.user_id, "/seen"), json=body, headers=headers())
        shown = await _bell(ava, payer.user_id)
    assert marked.status_code == 204
    notices = shown["notices"]
    assert [(each["kind"], each["is_read"]) for each in notices] == [
        ("plan_ends_today", False),
        ("plan_ends_soon", True),
    ]
    assert shown["unread"] == 1


async def test_seen_from_the_future_marks_nothing_added_later(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as ava:
        future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
        await ava.post(_path(payer.user_id, "/seen"), json={"up_to": future}, headers=headers())
        await _add(databases, payer.user_id, NoticeKind.PLAN_DELETION_SOON, {}, datetime.now(UTC))
        shown = await _bell(ava, payer.user_id)
    assert shown["unread"] == 1


async def test_seen_needs_a_time_with_its_zone(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as ava:
        body = {"up_to": "2026-12-28T10:00:00"}
        refused = await ava.post(_path(payer.user_id, "/seen"), json=body, headers=headers())
    assert refused.status_code == 422


async def test_the_admins_proof_notice_names_the_payer_who_allows_it(databases: Databases) -> None:
    admin, payer = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Citra Contoh", NAMES_SHOWN_FROM_VERSION)
    request = await signed_up(databases, payer, datetime.now(UTC))
    values = {"request_id": str(request.request_id), "months": 1}
    await _add(databases, admin.user_id, NoticeKind.PROOF_WAITING, values, datetime.now(UTC))
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, admin.user_id)
    notices = shown["notices"]
    assert notices[0]["payer"] == {
        "tag": payer.user_id.hex[:6],
        "yosan_username": None,  # shown only from v11
        "display_name": "Citra Contoh",
        "telegram_username": "citra_contoh",
    }
    assert "Citra" not in str(notices[0]["values"])  # the stored notice never has the name


async def test_the_payers_yosan_username_shows_from_its_agreement(databases: Databases) -> None:
    admin, payer = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Citra Contoh", USERNAMES_SHOWN_FROM_VERSION)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == payer.user_id).values(yosan_username="citra2")
        )
    request = await signed_up(databases, payer, datetime.now(UTC))
    values = {"request_id": str(request.request_id)}
    await _add(databases, admin.user_id, NoticeKind.PROOF_WAITING, values, datetime.now(UTC))
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, admin.user_id)
    payer_shown = shown["notices"][0]["payer"]
    assert payer_shown is not None
    assert (payer_shown["yosan_username"], payer_shown["telegram_username"]) == (
        "citra2",
        "citra_contoh",
    )


async def test_the_payers_name_stays_hidden_under_an_older_agreement(databases: Databases) -> None:
    admin, payer = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Citra Contoh", NAMES_SHOWN_FROM_VERSION - 1)
    request = await signed_up(databases, payer, datetime.now(UTC))
    values = {"request_id": str(request.request_id)}
    await _add(databases, admin.user_id, NoticeKind.PROOF_WAITING, values, datetime.now(UTC))
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, admin.user_id)
    payer_shown = shown["notices"][0]["payer"]
    assert payer_shown is not None
    assert (payer_shown["display_name"], payer_shown["telegram_username"]) == (None, None)


async def test_a_payer_being_deleted_is_not_named(databases: Databases) -> None:
    admin, payer = await add_payer(databases), await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Citra Contoh", NAMES_SHOWN_FROM_VERSION)
    request = await signed_up(databases, payer, datetime.now(UTC))
    values = {"request_id": str(request.request_id)}
    await _add(databases, admin.user_id, NoticeKind.PROOF_WAITING, values, datetime.now(UTC))
    owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
    async with databases.app.begin() as connection:
        await request_deletion(connection, owner, datetime.now(UTC))
    async with paying_ava(databases) as ava:
        shown = await _bell(ava, admin.user_id)
    assert shown["notices"][0]["payer"] is None


async def test_the_bell_works_while_plans_are_off(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, PaymentsSetup()) as ava:
        listed = await ava.get(_path(payer.user_id), headers=headers())
        body = {"up_to": datetime.now(UTC).isoformat()}
        marked = await ava.post(_path(payer.user_id, "/seen"), json=body, headers=headers())
    assert (listed.status_code, marked.status_code) == (200, 204)


async def test_the_bell_needs_the_callers_key(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as ava:
        refused = await ava.get(_path(payer.user_id), headers=headers(caller_key="wrong"))
    assert refused.status_code == 401
