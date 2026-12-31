"""No announcement goes to the chats of someone frozen for not paying (D142, D160): not queued
when it is published, not counted in the preview, and not sent to someone frozen since. What
still waits comes once the account is open again, and the bell keeps listing all of them."""

import uuid
from collections.abc import AsyncGenerator, Sequence
from dataclasses import replace
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import delete

from ava.bell.deliveries import telegram_due
from ava.content.plan_tables import paid_periods

from ...conftest import Databases
from ...support.announcements import (
    ANNOUNCEMENTS,
    deliveries_of,
    draft,
    owed_person,
    pay_for_a_month,
    published,
    written,
)
from ...support.ava_client import admin_headers, ava_client, headers
from ...support.payments import STARTS_ON, Payer, with_a_proof
from ...support.scripted_model import failing_model, services_with


@pytest.fixture
async def ava(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    """Yosan with plans on."""
    services = replace(services_with(failing_model()), plans_start_on=STARTS_ON)
    async with ava_client(databases.app, services) as client:
        yield client


async def _publish(ava: httpx.AsyncClient, admin: uuid.UUID) -> str:
    return (await published(ava, admin, written("big")))["announcement_id"]


async def _freeze_for_not_paying(databases: Databases, people: Sequence[uuid.UUID]) -> None:
    """As if the months they paid for were long over."""
    async with databases.owner.begin() as connection:
        await connection.execute(delete(paid_periods).where(paid_periods.c.user_id.in_(people)))


async def _due_on_telegram(ava: httpx.AsyncClient) -> list[str]:
    due = (await ava.get("/v1/announcements/telegram", headers=headers())).json()
    return [item["user_id"] for item in due]


async def _is_claimed(ava: httpx.AsyncClient, announcement_id: str, user_id: uuid.UUID) -> bool:
    body = {"announcement_id": announcement_id, "user_id": str(user_id)}
    claimed = await ava.post("/v1/announcements/claim", json=body, headers=headers())
    return claimed.json()["is_claimed"]


async def _owed_on_whatsapp(ava: httpx.AsyncClient, user_id: uuid.UUID) -> int:
    path = f"/v1/people/{user_id}/whatsapp/notices"
    return len((await ava.get(path, headers=headers())).json()["announcements"])


async def test_it_is_queued_for_nobody_frozen_for_not_paying(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    admin = await owed_person(databases)
    await owed_person(databases, is_paid=False)
    await owed_person(databases, "whatsapp", is_paid=False)
    announcement_id = await _publish(ava, admin)
    assert await deliveries_of(databases, announcement_id) == {admin: "telegram"}


async def test_the_preview_counts_nobody_frozen_for_not_paying(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    admin = await owed_person(databases)
    await owed_person(databases, is_paid=False)
    await owed_person(databases, "whatsapp", is_paid=False, language="en")
    made = await draft(ava, admin, written("big"))
    path = f"{ANNOUNCEMENTS}/{made['announcement_id']}/preview"
    preview = (await ava.get(path, headers=admin_headers())).json()
    assert preview["reach"] == {"telegram": 1, "whatsapp": 0}
    assert preview["languages"] == [{"language": "id", "shown_in": "id", "people": 1}]


async def test_someone_whose_proof_waits_for_the_admin_is_told(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    admin = await owed_person(databases)
    waiting = await owed_person(databases, is_paid=False)
    await with_a_proof(databases, Payer(waiting), datetime.now(UTC))
    announcement_id = await _publish(ava, admin)
    assert waiting in await deliveries_of(databases, announcement_id)


async def test_someone_frozen_since_publishing_hears_nothing_until_they_pay(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    on_telegram = await owed_person(databases)
    on_whatsapp = await owed_person(databases, "whatsapp")
    announcement_id = await _publish(ava, on_telegram)
    await _freeze_for_not_paying(databases, [on_telegram, on_whatsapp])
    assert await _due_on_telegram(ava) == []
    assert not await _is_claimed(ava, announcement_id, on_telegram)
    assert await _owed_on_whatsapp(ava, on_whatsapp) == 0
    for person in (on_telegram, on_whatsapp):
        await pay_for_a_month(databases, person)
    assert await _due_on_telegram(ava) == [str(on_telegram)]
    assert await _is_claimed(ava, announcement_id, on_telegram)
    assert await _owed_on_whatsapp(ava, on_whatsapp) == 1


async def test_frozen_people_dont_hold_up_the_ones_behind_them(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    first, second, last = sorted([await owed_person(databases) for _ in range(3)])
    await _publish(ava, first)
    await _freeze_for_not_paying(databases, [first, second])
    async with databases.app.connect() as connection:
        due = await telegram_due(connection, datetime.now(UTC), limit=1, starts_on=STARTS_ON)
    assert [item.user_id for item in due] == [last]


async def test_the_bell_still_lists_it_for_them(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    admin, frozen = await owed_person(databases), await owed_person(databases, is_paid=False)
    await _publish(ava, admin)
    bell = (await ava.get(f"/v1/people/{frozen}/bell", headers=headers())).json()
    assert len(bell["announcements"]) == 1
