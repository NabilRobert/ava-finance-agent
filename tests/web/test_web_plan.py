"""The Paket page's routes on the web back end (D135): they pass the signed-in person's own
request to Ava and back, with Ava's no-store kept so the bank details are never cached; they
answer 404 while plans are off; and Aktifkan never carries typed digits. The account to pay
to is part P's made-up sample, set here, so a developer's .env can't reach it."""

from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ava.content.account_tables import account_emails
from ava.entries.files import MAX_FILE_BYTES
from ava.payments.setup import PaymentsSetup

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.payments import FAKE_NUMBER, PLANS_ON, Payer, approved
from ..support.web_harness import Web, ava_http, web_for
from ..support.whatsapp_people import ready_person

TELEGRAM_ID = 515_151
OK = 200
CREATED = 201
NOT_FOUND = 404
PAYLOAD_TOO_LARGE = 413
SIGN_UP = {"plan": "pribadi", "months": 3}


@dataclass
class PlanPage:
    """A signed-in payer on the web, and the routes the Paket page calls."""

    web: Web
    payer: Payer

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
        yield PlanPage(web, payer)


async def _payer_on_telegram(databases: Databases) -> Payer:
    """Someone with Telegram, the newest agreement and an email: all a sign-up needs."""
    user_id = await ready_person(databases.owner, TELEGRAM_ID)
    address = f"{user_id.hex}@example.test"
    async with databases.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=address, email_key=address, verified_at=datetime.now(UTC)
            )
        )
    return Payer(user_id)


async def test_signing_up_on_the_web_shows_where_to_pay_and_is_never_cached(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        signed_up = await page.post("/api/plan/request", SIGN_UP)
        shown = await page.read()
    assert signed_up.status_code == CREATED
    assert shown.json()["request"]["state"] == "waiting_payment"
    assert shown.json()["pay_to"]["number"] == FAKE_NUMBER
    assert "no-store" in shown.headers["cache-control"]


async def test_paket_shows_the_signed_in_persons_own_plan_and_every_plan(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        shown = await page.web.browser.get("/api/plan")
    assert shown.json()["plan"] == "gratis"  # joined after the start: no free month
    assert [plan["name"] for plan in shown.json()["plans"]] == ["gratis", "pribadi"]


async def test_paket_routes_answer_404_while_plans_are_off(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path, PaymentsSetup()) as page:
        plan = await page.web.browser.get("/api/plan")
        shown = await page.read()
        signed_up = await page.post("/api/plan/request", SIGN_UP)
    assert {plan.status_code, shown.status_code, signed_up.status_code} == {NOT_FOUND}


async def test_cancelling_on_the_web_closes_the_request(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await page.post("/api/plan/request", SIGN_UP)
        cancelled = await page.web.browser.delete(
            "/api/plan/request", headers=page.web.change_headers()
        )
        shown = await page.read()
    assert cancelled.json()["state"] == "cancelled"
    assert shown.json()["pay_to"] is None


async def test_aktifkan_starts_an_approved_plan_whatever_digits_the_browser_sends(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await approved(databases, page.payer, datetime.now(UTC))
        started = await page.post("/api/plan/request/activation", {"code": "00000"})
    assert started.status_code == OK
    assert started.json()["status"] == "active"


async def test_a_proof_from_the_web_reaches_ava_and_waits_for_the_admin(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await page.post("/api/plan/request", SIGN_UP)
        files = {"file": ("bukti.jpg", jpeg(800, 600), "image/jpeg")}
        sent = await page.web.browser.post(
            "/api/plan/request/proofs", files=files, headers=page.web.change_headers()
        )
    assert sent.json()["state"] == "proof_sent"


async def test_a_proof_that_says_it_is_too_big_is_refused_before_it_is_read(
    databases: Databases, tmp_path: Path
) -> None:
    """The web refuses on the length the browser states, so it never takes in a huge body:
    the small photo actually sent here would otherwise reach Ava and be kept."""
    async with plan_page(databases, tmp_path) as page:
        await page.post("/api/plan/request", SIGN_UP)
        upload = page.web.browser.build_request(
            "POST",
            "/api/plan/request/proofs",
            files={"file": ("bukti.jpg", jpeg(800, 600), "image/jpeg")},
            headers=page.web.change_headers(),
        )
        upload.headers["content-length"] = str(2 * MAX_FILE_BYTES)
        refused = await page.web.browser.send(upload)
        shown = await page.read()
    assert refused.status_code == PAYLOAD_TOO_LARGE
    assert shown.json()["request"]["state"] == "waiting_payment"
