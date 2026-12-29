"""A signed-in payer on the web, for the Paket page's and Pembayaran's tests (D135, D136):
someone with Telegram, the newest agreement and an email, and the web routes they call. The
account to pay to is part P's made-up sample unless a test passes another setup."""

from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ava.content.account_tables import account_emails
from ava.payments.setup import PaymentsSetup

from ..conftest import Databases
from .payments import FAKE_CONTACT, PLANS_ON, Payer, set_contact_number
from .web_harness import Web, ava_http, web_for
from .whatsapp_people import ready_person

TELEGRAM_ID = 515_151
SIGN_UP = {"plan": "pribadi", "months": 3}


@dataclass
class PlanPage:
    """A signed-in payer on the web, and the routes the Paket page calls."""

    web: Web
    payer: Payer
    ava: httpx.AsyncClient  # Yosan itself, for a second browser such as the admin's

    async def read(self) -> httpx.Response:
        return await self.web.browser.get("/api/plan/request")

    async def post(self, path: str, body: Mapping[str, object] | None = None) -> httpx.Response:
        return await self.web.browser.post(path, json=body, headers=self.web.change_headers())


@asynccontextmanager
async def plan_page(
    databases: Databases, files_dir: Path, payments: PaymentsSetup = PLANS_ON
) -> AsyncGenerator[PlanPage]:
    async with ava_http(databases, files_dir, payments=payments) as ava, web_for(ava) as web:
        payer = await _payer_on_telegram(databases)
        await web.sign_in(TELEGRAM_ID)
        yield PlanPage(web, payer, ava)


async def _payer_on_telegram(databases: Databases) -> Payer:
    """Someone with Telegram, the newest agreement, an email and a contact number (D153): all
    a sign-up needs."""
    user_id = await ready_person(databases.owner, TELEGRAM_ID)
    address = f"{user_id.hex}@example.test"
    async with databases.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=address, email_key=address, verified_at=datetime.now(UTC)
            )
        )
    await set_contact_number(databases, user_id, FAKE_CONTACT)
    return Payer(user_id)
