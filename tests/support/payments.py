"""Helpers for the plan payment tests (D132 to D134): people who can pay, a made-up account
to pay to, and a request in any state. Nothing here is real."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import delete, insert, select, update

from ava.api.shared import AvaState
from ava.content.account_tables import account_emails
from ava.content.agreement_tables import agreement_acceptances
from ava.content.contact_tables import contact_numbers
from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.payments.bank import BankAccount
from ava.payments.decisions import approve
from ava.payments.requests import PlanRequest, request_by_id, sign_up
from ava.payments.setup import PaymentsSetup
from ava.payments.vocabulary import RequestState
from ava.plans.catalog import PlanName

from ..conftest import Databases
from .ava_client import admin_headers, ava_client, headers, jpeg
from .plans import JAKARTA, person_who_joined

FAKE_NUMBER = "0012003400"  # made up; starts with zeros, which must stay
FAKE_NAME = "Contoh Pemilik Rekening"
FAKE_PROVIDER = "Bank Contoh"
FAKE_CONTACT = "+6281200000001"  # made up
FAKE_ACCOUNT = BankAccount(SecretStr(FAKE_NUMBER), SecretStr(FAKE_NAME), SecretStr(FAKE_PROVIDER))
# Plans have started for every test that needs them on. Early enough that a payer who joined
# after it is past their own free month (D160) both today and on the tests' 2027 clocks.
STARTS_ON = date(2026, 10, 1)
PLANS_ON = PaymentsSetup(STARTS_ON, FAKE_ACCOUNT)
TELEGRAM_ID = 777_001


@dataclass(frozen=True)
class Payer:
    """A made-up person who can sign up: their id, and Ava's routes for them."""

    user_id: uuid.UUID

    @property
    def path(self) -> str:
        return f"/v1/people/{self.user_id}/plan-request"


def switch_plans(ava: FastAPI, is_on: bool) -> None:
    """Plans on, with the made-up account, or off, whatever a developer's .env says."""
    state: AvaState = ava.state.ava
    services = replace(state.services, plans_start_on=STARTS_ON if is_on else None)
    payments = PLANS_ON if is_on else PaymentsSetup()
    ava.state.ava = replace(state, services=services, payments=payments)


@asynccontextmanager
async def paying_ava(
    databases: Databases, setup: PaymentsSetup = PLANS_ON, files_dir: Path | None = None
) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_client(databases.app, files_dir=files_dir, payments=setup) as client:
        yield client


async def add_payer(
    databases: Databases, *, joined: datetime | None = None, zone: str = JAKARTA
) -> Payer:
    """Someone with an email, a made-up Yosan username (D144) and contact number (D153), all
    of which a sign-up needs; they joined after plans started unless told, so their free
    month ended on 1 November 2026."""
    user_id = await person_who_joined(databases, joined or datetime(2026, 10, 2, tzinfo=UTC), zone)
    async with databases.owner.begin() as connection:
        address = f"{user_id.hex}@example.test"
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=address, email_key=address, verified_at=datetime.now(UTC)
            )
        )
    await add_yosan_username(databases, user_id, f"p{user_id.hex[:12]}")
    await set_contact_number(databases, user_id, FAKE_CONTACT)
    return Payer(user_id)


async def set_contact_number(databases: Databases, user_id: uuid.UUID, number: str | None) -> None:
    """None takes it away, as for someone who paid before it was asked."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(contact_numbers).where(contact_numbers.c.user_id == user_id)
        )
        if number is not None:
            await connection.execute(
                insert(contact_numbers).values(
                    user_id=user_id, number=number, saved_at=datetime.now(UTC)
                )
            )


async def add_telegram(databases: Databases, user_id: uuid.UUID, name: str, version: int) -> None:
    """Gives them Telegram, a name, and the agreement `version` they accepted."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(
                telegram_user_id=TELEGRAM_ID + user_id.int % 1_000_000,
                display_name=name,
                username="_".join(name.lower().split()),
            )
        )
    await accept(databases, user_id, version)


async def accept(databases: Databases, user_id: uuid.UUID, version: int) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            agreement_acceptances.insert().values(
                user_id=user_id, version=version, accepted_at=datetime.now(UTC), channel="bot"
            )
        )


async def add_yosan_username(databases: Databases, user_id: uuid.UUID, name: str | None) -> None:
    """Sets their Yosan username; None takes it away, for a sign-up that needs one."""
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(yosan_username=name)
        )


async def add_whatsapp(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=user_id, whatsapp_id=f"{user_id.int % 10**12}@lid",
                connected_at=datetime.now(UTC),
            )
        )  # fmt: skip


async def signed_up(
    databases: Databases, payer: Payer, now: datetime, months: int = 1
) -> PlanRequest:
    async with databases.app.begin() as connection:
        return await sign_up(connection, payer.user_id, (PlanName.PRIBADI, months), now, True)


async def with_a_proof(
    databases: Databases, payer: Payer, now: datetime, months: int = 1
) -> PlanRequest:
    """A request the admin can decide on; its proof's file isn't there."""
    request = await signed_up(databases, payer, now, months)
    async with databases.app.begin() as connection:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.request_id == request.request_id)
            .values(state=RequestState.PROOF_SENT)
        )
    return await stored(databases, request.request_id)


async def approved(
    databases: Databases, payer: Payer, now: datetime, months: int = 1
) -> PlanRequest:
    request = await with_a_proof(databases, payer, now, months)
    async with databases.app.begin() as connection:
        return (await approve(connection, request.request_id, now, STARTS_ON)).request


async def stored(databases: Databases, request_id: uuid.UUID) -> PlanRequest:
    async with databases.app.connect() as connection:
        found = await request_by_id(connection, request_id)
    assert found is not None
    return found


async def request_states(databases: Databases, payer: Payer) -> list[RequestState]:
    """Every request of theirs, oldest first."""
    async with databases.app.connect() as connection:
        found = await connection.scalars(
            select(payment_requests.c.state)
            .where(payment_requests.c.user_id == payer.user_id)
            .order_by(payment_requests.c.created_at)
        )
    return [RequestState(state) for state in found.all()]


async def post_sign_up(client: httpx.AsyncClient, payer: Payer, months: int = 1) -> httpx.Response:
    body = {"plan": "pribadi", "months": months}
    return await client.post(payer.path, json=body, headers=headers())


async def send_proof(
    client: httpx.AsyncClient, payer: Payer, content: bytes | None = None
) -> httpx.Response:
    files = {"file": ("bukti.jpg", content or jpeg(800, 600), "image/jpeg")}
    return await client.post(f"{payer.path}/proofs", files=files, headers=headers())


async def send_code(client: httpx.AsyncClient, payer: Payer, code: str | None) -> httpx.Response:
    return await client.post(f"{payer.path}/activation", json={"code": code}, headers=headers())


async def decide(
    client: httpx.AsyncClient, request_id: str, action: str, body: dict[str, str] | None = None
) -> httpx.Response:
    path = f"/v1/admin/payments/{request_id}/{action}"
    return await client.post(path, json=body, headers=admin_headers())


async def bring_to(
    client: httpx.AsyncClient, payer: Payer, state: RequestState, months: int = 1
) -> dict[str, object]:
    """Takes someone with no open request to `state` through Ava's own routes, as they and
    the admin would, for a test or a local try-out. Returns their request."""
    request_id = str((await post_sign_up(client, payer, months)).json()["request_id"])
    if state == RequestState.CANCELLED:
        await client.delete(payer.path, headers=headers())
    elif state != RequestState.WAITING_PAYMENT:
        await send_proof(client, payer)
    if state == RequestState.REJECTED:
        await decide(client, request_id, "reject", {"reason": "Nominalnya kurang"})
    if state in (RequestState.APPROVED, RequestState.ACTIVE, RequestState.UNDONE):
        await decide(client, request_id, "approve")
    if state == RequestState.ACTIVE:
        await send_code(client, payer, None)
    if state == RequestState.UNDONE:
        await decide(client, request_id, "undo")
    mine = await client.get(payer.path, headers=headers())
    return mine.json()["request"]


def days_later(now: datetime, days: int) -> datetime:
    return now + timedelta(days=days)
