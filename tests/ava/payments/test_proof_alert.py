"""What the admin hears when a proof arrives (D141): one message and one bell notice for each
try, with the payer named as the Pembayaran list names them, and never the bank details."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import update

from ava.agreement import CURRENT_VERSION, NAMES_SHOWN_FROM_VERSION, USERNAMES_SHOWN_FROM_VERSION
from ava.content.tables import users
from ava.payments.proof_alert import tell_admin
from ava.payments.vocabulary import RequestState

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_NAME,
    FAKE_NUMBER,
    FAKE_PROVIDER,
    PLANS_ON,
    Payer,
    add_payer,
    add_telegram,
    add_whatsapp,
    add_yosan_username,
    admin_headers,
    bring_to,
    decide,
    paying_ava,
    post_sign_up,
    send_proof,
    with_a_proof,
)
from ...support.report_fakes import RecordedAlerts

PDF, OTHER_PDF = b"%PDF-1.7 made up", b"%PDF-1.7 another"
ADMIN_TELEGRAM_ID = 9001
LINK = "\nCheck it: http://127.0.0.1:8080/admin/payments"


class BrokenAlerts:
    def send(self, text: str) -> None:
        raise TimeoutError(text)


@asynccontextmanager
async def _telling(
    databases: Databases, alerts: RecordedAlerts | BrokenAlerts | None
) -> AsyncGenerator[httpx.AsyncClient]:
    setup = replace(PLANS_ON, alerts=alerts, admin_telegram_id=ADMIN_TELEGRAM_ID)
    async with paying_ava(databases, setup) as client:
        yield client


async def _add_admin(databases: Databases) -> Payer:
    admin = await add_payer(databases)
    await add_telegram(databases, admin.user_id, "Admin", CURRENT_VERSION)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == admin.user_id)
            .values(telegram_user_id=ADMIN_TELEGRAM_ID)
        )
    return admin


async def _message_about(databases: Databases, payer: Payer, months: int = 3) -> str:
    alerts = RecordedAlerts()
    async with _telling(databases, alerts) as client:
        await post_sign_up(client, payer, months)
        kept = await send_proof(client, payer)
        assert kept.status_code == 200, kept.text
    [message] = alerts.sent
    return message


async def test_the_admin_reads_who_paid_how_much_and_for_how_long(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh\nOrang", USERNAMES_SHOWN_FROM_VERSION)
    await add_yosan_username(databases, payer.user_id, "contoh.yosan")
    tag = payer.user_id.hex[:6]
    # The line break in the name can't add a line to the message.
    assert await _message_about(databases, payer) == (
        "💰 Proof of payment: Pribadi, 3 months, Rp120.000.\n"
        f"Yosan: contoh.yosan · Telegram: Contoh Orang @contoh_orang · #{tag}{LINK}"
    )


async def test_an_older_agreement_keeps_the_name_back(databases: Databases) -> None:
    """Sent straight to the message: the gate asks someone this far back to accept first."""
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", NAMES_SHOWN_FROM_VERSION - 1)
    tag = payer.user_id.hex[:6]
    request, alerts = await with_a_proof(databases, payer, datetime.now(UTC)), RecordedAlerts()
    await tell_admin(databases.app, alerts, request, "http://127.0.0.1:8080/")
    assert alerts.sent == [
        f"💰 Proof of payment: Pribadi, 1 month, Rp40.000.\n#{tag} on Telegram{LINK}"
    ]


async def test_someone_on_whatsapp_is_named_by_their_tag(databases: Databases) -> None:
    payer = await add_payer(databases)
    await add_whatsapp(databases, payer.user_id)
    message = await _message_about(databases, payer)
    assert f"\n#{payer.user_id.hex[:6]} on WhatsApp\n" in message


async def test_only_the_first_proof_of_each_try_is_told(databases: Databases) -> None:
    admin, payer = await _add_admin(databases), await add_payer(databases)
    alerts = RecordedAlerts()
    async with _telling(databases, alerts) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        told: list[int] = []
        for content in (PDF, PDF, OTHER_PDF):
            await send_proof(client, payer, content)
            told.append(len(alerts.sent))
        await decide(client, request_id, "reject", {"reason": "Fotonya buram"})
        await send_proof(client, payer, PDF)
        told.append(len(alerts.sent))
        bell = await client.get(f"/v1/people/{admin.user_id}/bell", headers=headers())
    assert told == [1, 1, 1, 2]
    assert bell.status_code == 200, bell.text
    assert [notice["values"] for notice in bell.json()["notices"]] == [
        {
            "request_id": request_id,
            "tag": payer.user_id.hex[:6],
            "months": 1,
            "amount_minor": 40_000,
            "currency": "IDR",
        }
    ] * 2


async def test_a_message_never_holds_the_bank_details(databases: Databases) -> None:
    message = await _message_about(databases, await add_payer(databases))
    for detail in (FAKE_NUMBER, FAKE_NAME, FAKE_PROVIDER):
        assert detail not in message


@pytest.mark.parametrize("alerts", [None, BrokenAlerts()])
async def test_an_untold_admin_never_costs_the_upload_or_logs_the_name(
    databases: Databases, caplog: pytest.LogCaptureFixture, alerts: BrokenAlerts | None
) -> None:
    caplog.set_level(logging.DEBUG)
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", NAMES_SHOWN_FROM_VERSION)
    async with _telling(databases, alerts) as client:
        await post_sign_up(client, payer)
        kept = await send_proof(client, payer)
    assert (kept.status_code, kept.json()["state"]) == (200, "proof_sent")
    logged = [record.getMessage() for record in caplog.records]
    assert any("payment_alert_" in line for line in logged)
    assert not any("Contoh Orang" in line for line in logged if "INSERT" not in line)


async def test_the_badge_counts_only_requests_with_a_proof_to_check(databases: Databases) -> None:
    path = "/v1/admin/payments/waiting-proofs"
    async with paying_ava(databases) as client:
        for state in RequestState:
            await bring_to(client, await add_payer(databases), state)
        counted = await client.get(path, headers=admin_headers())
        refused = await client.get(path, headers=headers())
    assert (counted.json(), refused.status_code) == ({"waiting": 1}, 401)
