"""A WhatsApp chat end to end, offline: signed events into the service's webhook, Ava on the
test database behind it, and a fake WAHA that keeps what Yosan sent back.

    async with talk(databases.app) as chat:
        replies = await chat.say(LID, "kopi 35rb")

Nothing here reaches a network, a model or a real number.
"""

import json
import tempfile
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

import httpx
from fastapi import FastAPI
from pydantic_ai.models.function import FunctionModel
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement import CURRENT_VERSION
from ava.api.app import create_app
from ava.settings import AvaSettings
from ava_client.whatsapp import OwnerTelegramJson
from bot.language import Language
from whatsapp.admin_notice import JoinedBy
from whatsapp.app import TelegramNotices, create_whatsapp_app
from whatsapp.sign_up_lines import SIGN_UP_LINES

from .ava_client import (
    ADMIN_KEY,
    CALLER_KEY,
    MASTER_KEY,
    OPERATOR_CONTACT,
    OPERATOR_NAME,
    headers,
)
from .payments import switch_plans
from .report_fakes import reports_on
from .scripted_model import failing_model, services_with
from .whatsapp_fixtures import (
    FakeWaha,
    WahaEvent,
    checked_settings,
    signed_headers,
    text_event,
)

NUMBER: Final = "628000000001"  # Yosan's number, invented


def is_agreement(texts: list[str], language: Language = "id") -> bool:
    """One reply holding the agreement's summary, its heading in bold on a line of its own
    (D89): alone, or inside a stranger's newcomer guide."""
    summary = SIGN_UP_LINES[language].summary
    heading = summary.partition("\n")[0].format(version=CURRENT_VERSION)
    return len(texts) == 1 and f"*{heading}*\n" in texts[0]


class RecordedAlerts:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, text: str) -> None:
        self.texts.append(text)


class RecordedOwners:
    """The owner's Telegram notices that a WhatsApp joined (bug 138d), instead of Telegram."""

    def __init__(self) -> None:
        self.told: list[OwnerTelegramJson] = []

    async def tell_whatsapp_connected(self, owner: OwnerTelegramJson, /) -> None:
        self.told.append(owner)


class RecordedNewcomers:
    """The admin's newcomer notices, as Yosan ids, instead of Telegram (D89)."""

    def __init__(self) -> None:
        self.told: list[str] = []
        self.joined_by: list[JoinedBy] = []

    async def tell(self, user_id: str, joined_by: JoinedBy) -> None:
        self.told.append(user_id)
        self.joined_by.append(joined_by)


@dataclass
class Talk:
    service: httpx.AsyncClient  # the WhatsApp service, as WAHA calls it
    ava: httpx.AsyncClient  # Ava's API, as the web calls it
    waha: FakeWaha
    alerts: RecordedAlerts = field(default_factory=RecordedAlerts)
    newcomers: RecordedNewcomers = field(default_factory=RecordedNewcomers)
    owners: RecordedOwners = field(default_factory=RecordedOwners)
    service_app: FastAPI | None = None  # the service itself, to run its lifespan; None: not kept
    ava_app: FastAPI | None = None  # Ava itself, to give it a fake Google; None: not kept

    async def post(self, event: WahaEvent) -> httpx.Response:
        body = json.dumps(event).encode()
        return await self.service.post("/webhook", content=body, headers=signed_headers(body))

    async def send(self, event: WahaEvent) -> list[str]:
        """The texts Yosan sent back for this one event."""
        before = len(self.waha.texts)
        response = await self.post(event)
        assert response.status_code == 200, response.status_code
        return self.waha.texts[before:]

    async def say(self, chat: str, text: str) -> list[str]:
        return await self.send(text_event(chat, text))

    async def new_code(self, user_id: uuid.UUID) -> str:
        """The code the web's "Connect WhatsApp" shows."""
        response = await self.ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
        assert response.status_code == 200, response.text
        return str(response.json()["code"])


@asynccontextmanager
async def talk(
    engine: AsyncEngine,
    model: FunctionModel | None = None,
    is_web_signup_on: bool = False,
    is_reports_on: bool = False,
    is_assets_open: bool = False,
    is_paying: bool = False,
    support_email: str | None = None,
) -> AsyncGenerator[Talk]:
    """The service and Ava wired together. `model` answers questions; by default it fails.
    Web sign-up's switch is off, as in production until it is tested (D94), and so is
    reports' (D98) unless `is_reports_on`, and assets' (D51) unless `is_assets_open`.
    With `is_paying`, plans have started and there is a made-up account to pay to (D133)."""
    with tempfile.TemporaryDirectory() as scratch:
        settings = AvaSettings(
            caller_key=CALLER_KEY,
            admin_key=ADMIN_KEY,
            master_key=MASTER_KEY,
            files_dir=Path(scratch),
            whatsapp_number=NUMBER,
            operator_name=OPERATOR_NAME,
            operator_contact=OPERATOR_CONTACT,
            web_signup_on=is_web_signup_on,
        )
        services = replace(services_with(model or failing_model()), reports_on=is_reports_on)
        ava_app = create_app(settings, engine, services)
        ava_app.state.ava = replace(
            ava_app.state.ava, reports=reports_on() if is_reports_on else None
        )
        switch_plans(ava_app, is_paying)
        ava_transport = httpx.ASGITransport(app=ava_app)
        waha, alerts, newcomers = FakeWaha(), RecordedAlerts(), RecordedNewcomers()
        owners = RecordedOwners()
        service_app = create_whatsapp_app(
            replace(
                checked_settings(CALLER_KEY),
                is_web_signup_on=is_web_signup_on,
                is_reports_on=is_reports_on,
                is_assets_open=is_assets_open,
                support_email=support_email,
                is_offer_told=is_paying,
            ),
            waha_transport=waha.transport(),
            ava_transport=ava_transport,
            alerts=alerts,
            notices=TelegramNotices(newcomers, owners),
        )
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=service_app), base_url="http://whatsapp"
            ) as service,
            httpx.AsyncClient(transport=ava_transport, base_url="http://ava") as ava,
        ):
            yield Talk(service, ava, waha, alerts, newcomers, owners, service_app, ava_app)
