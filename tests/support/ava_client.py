"""Helpers for testing Ava's API: an app on a test database, people, and a valid attach."""

import base64
import io
import tempfile
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api.app import create_app
from ava.api.shared import ReportsSetup
from ava.ask.answer import AskServices
from ava.content.tables import businesses, memberships, users
from ava.payments.setup import PaymentsSetup
from ava.settings import AvaSettings
from ava.signin.email_sender import EmailSender

CALLER_KEY = "test-caller-key"
ADMIN_KEY = "test-admin-key"
MASTER_KEY = base64.b64encode(b"k" * 32).decode()
OPERATOR_NAME = "Test Operator"
OPERATOR_CONTACT = "operator@example.test"
SUPPORT_EMAIL = "support@us.example.com"  # .test is no address to the email check


@asynccontextmanager
async def ava_client(
    engine: AsyncEngine,
    services: AskServices | None = None,
    files_dir: Path | None = None,
    operator: tuple[str | None, str | None] = (OPERATOR_NAME, OPERATOR_CONTACT),
    email_sender: EmailSender | None = None,
    reports: ReportsSetup | None = None,
    payments: PaymentsSetup | None = None,
) -> AsyncGenerator[httpx.AsyncClient]:
    """Files go to `files_dir`, or to a folder removed afterwards when the test doesn't look.
    Email codes go to `email_sender` (a FakeEmailSender); without one, Ava has no sender.
    Reports are off unless `reports` is given, whatever a developer's .env says (D98); so are
    plans and the account to pay to, unless `payments` is (D133)."""
    with tempfile.TemporaryDirectory() as scratch:
        settings = AvaSettings(
            caller_key=CALLER_KEY,
            admin_key=ADMIN_KEY,
            master_key=MASTER_KEY,
            files_dir=files_dir or Path(scratch),
            operator_name=operator[0],
            operator_contact=operator[1],
        )
        app = create_app(settings, engine, services or _offline_services())
        # Web sign-up off whatever a developer's .env says; its tests use ava_http (D94).
        app.state.ava = replace(
            app.state.ava,
            email_sender=email_sender,
            is_web_signup_on=False,
            reports=reports,
            payments=payments or PaymentsSetup(),
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://ava"
        ) as client:
            yield client


def _offline_services() -> AskServices:
    """Services that never reach a real model: no categoriser, and answers that fail.

    Without them create_app builds the real ones, and a draft with an unknown word
    would ask a paid model for its category (D31).
    """
    from .scripted_model import failing_model, services_with  # it imports this module

    return services_with(failing_model())


async def add_person(engine: AsyncEngine, business_id: uuid.UUID | None = None) -> uuid.UUID:
    """A user, optionally a member of a new business with that id."""
    user_id, now = uuid.uuid4(), datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(users.insert().values(user_id=user_id, created_at=now))
        if business_id is not None:
            await connection.execute(
                businesses.insert().values(business_id=business_id, created_at=now)
            )
            await connection.execute(
                memberships.insert().values(user_id=user_id, business_id=business_id, role="owner")
            )
    return user_id


def jpeg(width: int = 3000, height: int = 2000) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="JPEG")
    return output.getvalue()


def attach_form(user_id: uuid.UUID, **changes: object) -> dict[str, str]:
    form = {
        "user_id": str(user_id),
        "document_type": "receipt",
        "entry_id": str(uuid.uuid4()),
        "transaction_name": "Groceries",
        "amount_minor": "125000",
        "currency": "IDR",
        "occurred_on": "2026-12-01",
    }
    form.update({key: str(value) for key, value in changes.items()})
    return {key: value for key, value in form.items() if value != "None"}


def headers(
    idempotency_key: str | None = None, caller_key: str | None = CALLER_KEY
) -> dict[str, str]:
    values = {"Idempotency-Key": idempotency_key or str(uuid.uuid4())}
    if caller_key is not None:
        values["X-Caller-Key"] = caller_key
    return values


def admin_headers(admin_key: str | None = ADMIN_KEY) -> dict[str, str]:
    values = {"X-Caller-Key": CALLER_KEY}
    if admin_key is not None:
        values["X-Admin-Key"] = admin_key
    return values
