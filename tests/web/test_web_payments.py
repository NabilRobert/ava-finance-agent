"""The admin's Pembayaran routes on the web back end (src/web/routes/payments.py, D136): only
the admin lists and decides payments; the list keeps Ava's no-store, as it holds the bank
details; a proof opens with a receipt's safe headers; and the list works while plans are
off, so the bank details can be checked before launch. The account is part P's made-up
sample."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from ava.payments.setup import PaymentsSetup

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.payments import FAKE_ACCOUNT, FAKE_NUMBER
from ..support.plan_web import SIGN_UP, PlanPage, plan_page
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, web_for

FORBIDDEN = 403
UNPROCESSABLE = 422


@dataclass
class Desk:
    """A payer who signed up on the web, and the admin's console beside them."""

    page: PlanPage
    console: Web
    request_id: str

    async def send_proof(self) -> None:
        payer = self.page.web
        files = {"file": ("bukti.jpg", jpeg(800, 600), "image/jpeg")}
        sent = await payer.browser.post(
            "/api/plan/request/proofs", files=files, headers=payer.change_headers()
        )
        assert sent.status_code == 200, sent.text

    async def decide(self, action: str, body: dict[str, str] | None = None) -> dict[str, object]:
        path = f"/api/admin/payments/{self.request_id}/{action}"
        decided = await self.console.browser.post(
            path, json=body, headers=self.console.change_headers()
        )
        assert decided.status_code == 200, decided.text
        return decided.json()["request"]


@asynccontextmanager
async def desk(databases: Databases, files_dir: Path) -> AsyncGenerator[Desk]:
    async with plan_page(databases, files_dir) as page, web_for(page.ava) as console:
        signed_up = await page.post("/api/plan/request", SIGN_UP)
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield Desk(page, console, str(signed_up.json()["request_id"]))


async def test_the_admin_sees_a_waiting_payment_and_the_bank_details_never_cached(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        listed = await payments.console.browser.get("/api/admin/payments?view=history")
    assert [item["request"]["request_id"] for item in listed.json()["items"]] == [
        payments.request_id
    ]
    assert listed.json()["pay_to"]["number"] == FAKE_NUMBER
    assert "no-store" in listed.headers["cache-control"]


async def test_only_the_admin_lists_or_decides_payments(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        payer = payments.page.web
        listed = await payer.browser.get("/api/admin/payments")
        approved = await payer.browser.post(
            f"/api/admin/payments/{payments.request_id}/approve", headers=payer.change_headers()
        )
    assert (listed.status_code, approved.status_code) == (FORBIDDEN, FORBIDDEN)


async def test_setujui_on_the_web_gives_the_payer_a_code(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        approved = await payments.decide("approve")
        shown = await payments.page.read()
    assert approved["state"] == "approved"
    assert shown.json()["request"]["code"] == approved["code"] is not None


async def test_tolak_on_the_web_needs_a_reason_and_the_payer_reads_it(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        path = f"/api/admin/payments/{payments.request_id}/reject"
        headers = payments.console.change_headers()
        await payments.send_proof()
        empty = await payments.console.browser.post(path, json={"reason": ""}, headers=headers)
        rejected = await payments.decide("reject", {"reason": "Jumlahnya kurang"})
    assert empty.status_code == UNPROCESSABLE
    assert (rejected["state"], rejected["reject_reason"]) == ("rejected", "Jumlahnya kurang")


async def test_batalkan_on_the_web_takes_an_approval_back(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.decide("approve")
        undone = await payments.decide("undo")
    assert (undone["state"], undone["active_until"]) == ("undone", None)


async def test_a_proof_opens_for_the_admin_with_a_receipts_safe_headers(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.send_proof()
        listed = await payments.console.browser.get("/api/admin/payments")
        [proof] = listed.json()["items"][0]["proofs"]
        opened = await payments.console.browser.get(
            f"/api/admin/payments/{payments.request_id}/proofs/{proof['proof_id']}"
        )
    assert opened.headers["content-type"].startswith("image/")  # Ava keeps a shrunk WebP
    assert opened.headers["x-content-type-options"] == "nosniff"
    assert opened.headers["content-disposition"].startswith("inline")


async def test_the_admin_checks_the_bank_details_while_plans_are_off(
    databases: Databases, tmp_path: Path
) -> None:
    off_with_an_account = PaymentsSetup(None, FAKE_ACCOUNT)
    async with (
        plan_page(databases, tmp_path, off_with_an_account) as page,
        web_for(page.ava) as console,
    ):
        await console.sign_in(ADMIN_TELEGRAM_ID)
        listed = await console.browser.get("/api/admin/payments")
    assert (listed.json()["items"], listed.json()["pay_to"]["number"]) == ([], FAKE_NUMBER)
