"""The admin makes someone a test user or ends it (D161, src/ava/people/mark_test_user.py): an
account frozen for not paying opens at once on every channel, a reminder written earlier
reaches nobody any more, and what was paid for or asked for is found again afterwards."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava.payments.vocabulary import RequestState
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import (
    due_telegram_reminders,
    owed_web_reminder,
    owed_whatsapp_reminder,
    still_true_reminders,
)

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, admin_headers, ava_client, headers
from ...support.bot_conversation import talk_to_bot
from ...support.payments import PLANS_ON, STARTS_ON, Payer, add_payer, bring_to
from ...support.plans import JAKARTA, add_paid_period, move_join_day
from ...support.scripted_model import failing_model, services_with
from ...support.whatsapp_people import connected_person
from ...support.whatsapp_talk import talk

PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
TELEGRAM_ID = 555_161


@asynccontextmanager
async def _ava(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    """Ava with plans started and an account to pay to."""
    services = replace(services_with(failing_model()), plans_start_on=STARTS_ON)
    async with ava_client(databases.app, services=services, payments=PLANS_ON) as client:
        yield client


def _today() -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(JAKARTA)).date()


async def _make(
    client: httpx.AsyncClient, user_id: uuid.UUID, actor: uuid.UUID | None = None
) -> httpx.Response:
    body = {"actor_user_id": None if actor is None else str(actor)}
    path = f"/v1/admin/people/{user_id}/test-user"
    return await client.post(path, json=body, headers=admin_headers())


async def _end(
    client: httpx.AsyncClient, user_id: uuid.UUID, actor: uuid.UUID | None = None
) -> httpx.Response:
    params = {} if actor is None else {"actor_user_id": str(actor)}
    path = f"/v1/admin/people/{user_id}/test-user"
    return await client.delete(path, params=params, headers=admin_headers())


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    return await client.post("/v1/entries/drafts", json=body, headers=headers())


async def _plan(client: httpx.AsyncClient, user_id: uuid.UUID) -> dict[str, object]:
    found = await client.get("/v1/plan", params={"user_id": str(user_id)}, headers=headers())
    assert found.status_code == 200, found.text
    return found.json()


async def _is_marked(databases: Databases, user_id: uuid.UUID) -> bool:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(
            select(users.c.is_test_user).where(users.c.user_id == user_id)
        )
    return bool(found)


async def test_an_account_frozen_for_not_paying_opens_at_once_and_ending_it_freezes_it_again(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with _ava(databases) as client:
        frozen = await _draft(client, payer.user_id)
        made = await _make(client, payer.user_id)
        opened, plan = await _draft(client, payer.user_id), await _plan(client, payer.user_id)
        ended = await _end(client, payer.user_id)
        frozen_again = await _draft(client, payer.user_id)
    assert (frozen.status_code, frozen.json()["reason"]) == (403, "unpaid")
    assert (made.status_code, made.json()) == (200, {"status": "test_user"})
    assert opened.status_code == 200
    assert (plan["reason"], plan["is_test_user"], plan["ends_on"]) == ("test_user", True, None)
    assert (ended.status_code, ended.json()) == (200, {"status": "ended"})
    assert (frozen_again.status_code, frozen_again.json()["reason"]) == (403, "unpaid")


async def test_whatsapp_records_again_at_once(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await move_join_day(databases, user_id, PAST_THE_FREE_MONTH)
    async with talk(databases.app, is_paying=True) as chat:
        frozen = "\n".join(await chat.say(lid, "kopi 35rb"))
        await _make(chat.ava, user_id)
        opened = "\n".join(await chat.say(lid, "kopi 35rb"))
    assert "35.000" not in frozen
    assert "35.000" in opened


async def test_telegram_records_again_at_once(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        user_id = await conversation.user_id()
        await move_join_day(databases, user_id, PAST_THE_FREE_MONTH)
        before = len(conversation.seen())
        await conversation.person.say("kopi 35rb")
        frozen = "\n".join(conversation.seen()[before:])
        async with _ava(databases) as client:
            await _make(client, user_id)
        before = len(conversation.seen())
        await conversation.person.say("kopi 35rb")
        opened = "\n".join(conversation.seen()[before:])
    assert "35.000" not in frozen
    assert "35.000" in opened


async def _is_reminded_of_the_freeze(
    databases: Databases, user_id: uuid.UUID, telegram_user_id: int | None
) -> None:
    now = datetime.now(UTC)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(telegram_user_id=telegram_user_id)
        )
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.LAST_EXTRA_DAY,
                ends_on=_today() - timedelta(days=3),
                owed_at=now,
                owed_on=_today(),
            )
        )


async def _told_where(databases: Databases, user_id: uuid.UUID) -> set[str]:
    """Where the person would still read the reminder; the emails read `still_true_reminders`."""
    now = datetime.now(UTC)
    async with databases.app.connect() as connection:
        found = {
            "telegram": await due_telegram_reminders(connection, now),
            "whatsapp": await owed_whatsapp_reminder(connection, user_id, now),
            "web": await owed_web_reminder(connection, user_id, now),
            "email": (await connection.execute(still_true_reminders(now))).all(),
        }
    return {channel for channel, reminder in found.items() if reminder}


@pytest.mark.parametrize(
    ("telegram_user_id", "channels"),
    [(TELEGRAM_ID, {"telegram", "web", "email"}), (None, {"whatsapp", "web", "email"})],
)
async def test_a_freeze_reminder_written_before_reaches_a_test_user_nowhere(
    databases: Databases, telegram_user_id: int | None, channels: set[str]
) -> None:
    payer = await add_payer(databases)
    await _is_reminded_of_the_freeze(databases, payer.user_id, telegram_user_id)
    assert await _told_where(databases, payer.user_id) == channels
    async with _ava(databases) as client:
        await _make(client, payer.user_id)
        assert await _told_where(databases, payer.user_id) == set()


async def test_doing_either_twice_changes_nothing_and_says_so(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with _ava(databases) as client:
        not_yet = await _end(client, payer.user_id)
        await _make(client, payer.user_id)
        again = await _make(client, payer.user_id)
        assert await _is_marked(databases, payer.user_id)
        await _end(client, payer.user_id)
        ended_again = await _end(client, payer.user_id)
    assert (not_yet.status_code, again.status_code, ended_again.status_code) == (404, 409, 404)
    assert not await _is_marked(databases, payer.user_id)


async def test_ending_it_finds_the_paid_days_again(databases: Databases) -> None:
    payer = await add_payer(databases)
    last_day = _today() + timedelta(days=20)
    await add_paid_period(databases, payer.user_id, _today() - timedelta(days=9), last_day)
    async with _ava(databases) as client:
        await _make(client, payer.user_id)
        await _end(client, payer.user_id)
        plan = await _plan(client, payer.user_id)
    assert (plan["reason"], plan["ends_on"]) == ("paid", last_day.isoformat())


async def _request_of(client: httpx.AsyncClient, payer: Payer) -> dict[str, object]:
    found = await client.get(f"/v1/people/{payer.user_id}/plan-request", headers=headers())
    return found.json()["request"]


async def test_an_open_payment_request_stays_as_it_is_through_both(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with _ava(databases) as client:
        await bring_to(client, payer, RequestState.PROOF_SENT)
        before = await _request_of(client, payer)
        await _make(client, payer.user_id)
        as_test_user = await _request_of(client, payer)
        await _end(client, payer.user_id)
        after, plan = await _request_of(client, payer), await _plan(client, payer.user_id)
    assert before["state"] == "proof_sent"
    assert before == as_test_user == after
    assert plan["payment_waiting"] == "check"  # and it holds off the freeze, as before


@pytest.mark.parametrize("status", [ApprovalStatus.PENDING, ApprovalStatus.DECLINED])
async def test_only_someone_let_in_can_be_made_one_or_stop_being_one(
    databases: Databases, status: ApprovalStatus
) -> None:
    payer = await add_payer(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == payer.user_id).values(approval_status=status)
        )
    async with _ava(databases) as client:
        made, ended = await _make(client, payer.user_id), await _end(client, payer.user_id)
    assert (made.status_code, ended.status_code) == (409, 404)
    assert not await _is_marked(databases, payer.user_id)


async def test_the_admins_own_account_and_a_caller_without_the_admin_key_are_refused(
    databases: Databases,
) -> None:
    admin = (await add_payer(databases)).user_id
    path = f"/v1/admin/people/{admin}/test-user"
    no_admin_key = {"X-Caller-Key": CALLER_KEY}
    async with _ava(databases) as client:
        own = [await _make(client, admin, actor=admin), await _end(client, admin, actor=admin)]
        keyless = [
            await client.post(path, headers=no_admin_key),
            await client.delete(path, headers=no_admin_key),
        ]
    assert [each.status_code for each in own] == [409, 409]
    assert all(each.status_code in (401, 403) for each in keyless)
    assert not await _is_marked(databases, admin)
