"""An account frozen for not paying is sent nothing by itself but what is about its plan
(D160, bug 297): no daily summary, on Telegram or with WhatsApp's first reply. The lost
sheet's notice is in tests/whatsapp/test_whatsapp_lost_sheet_notice.py."""

from collections.abc import AsyncGenerator
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta

import httpx
import pytest
from sqlalchemy import update

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.payments import (
    STARTS_ON,
    Payer,
    accept,
    add_payer,
    add_telegram,
    add_whatsapp,
    with_a_proof,
)
from ...support.plans import add_paid_period
from ...support.scripted_model import failing_model, services_with

MIDNIGHT = time(0)  # a summary's time that has always come, whenever the tests run


@pytest.fixture
async def ava(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    services = replace(services_with(failing_model()), plans_start_on=STARTS_ON)
    async with ava_client(databases.app, services) as client:
        yield client


async def _unpaid_on_telegram(databases: Databases) -> Payer:
    """Their free month and the extra days are over, and nothing was paid."""
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Rina", CURRENT_VERSION)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == payer.user_id).values(summary_time=MIDNIGHT)
        )
    return payer


async def _unpaid_on_whatsapp(databases: Databases) -> Payer:
    payer = await add_payer(databases)
    await add_whatsapp(databases, payer.user_id)
    await accept(databases, payer.user_id, CURRENT_VERSION)
    return payer


async def _paid_until_yesterday(databases: Databases, payer: Payer) -> None:
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    await add_paid_period(databases, payer.user_id, yesterday - timedelta(days=30), yesterday)


async def _is_due_on_telegram(ava: httpx.AsyncClient, payer: Payer) -> bool:
    due = (await ava.get("/v1/daily-summaries/due", headers=headers())).json()["summaries"]
    return str(payer.user_id) in [each["user_id"] for each in due]


async def _comes_on_whatsapp(ava: httpx.AsyncClient, payer: Payer) -> bool:
    path = f"/v1/people/{payer.user_id}/whatsapp/summary"
    return (await ava.get(path, headers=headers())).json()["summary"] is not None


async def test_the_bot_is_given_no_summary_for_them(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    payer = await _unpaid_on_telegram(databases)
    assert not await _is_due_on_telegram(ava, payer)


async def test_the_first_whatsapp_reply_brings_them_no_summary(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    payer = await _unpaid_on_whatsapp(databases)
    assert not await _comes_on_whatsapp(ava, payer)


async def test_the_summary_comes_while_a_proof_waits_for_the_admin(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    on_telegram = await _unpaid_on_telegram(databases)
    on_whatsapp = await _unpaid_on_whatsapp(databases)
    for payer in (on_telegram, on_whatsapp):
        await with_a_proof(databases, payer, datetime.now(UTC))
    assert await _is_due_on_telegram(ava, on_telegram)
    assert await _comes_on_whatsapp(ava, on_whatsapp)


async def test_the_summary_still_comes_in_the_extra_days(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    on_telegram = await _unpaid_on_telegram(databases)
    on_whatsapp = await _unpaid_on_whatsapp(databases)
    for payer in (on_telegram, on_whatsapp):
        await _paid_until_yesterday(databases, payer)
    assert await _is_due_on_telegram(ava, on_telegram)
    assert await _comes_on_whatsapp(ava, on_whatsapp)
