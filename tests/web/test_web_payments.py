"""The admin's Pembayaran routes on the web back end (src/web/routes/payments.py, D136): only
the admin lists and decides payments; the list keeps Ava's no-store, as it holds the bank
details; a proof opens with a receipt's safe headers; and the list works while plans are
off, so the bank details can be checked before launch. The account is part P's made-up
sample. After each action the payer hears it on Telegram once, with no code or reason."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ava.payments.admin_filters import admins_day
from ava.payments.setup import PaymentsSetup
from ava.payments.vocabulary import RequestState
from ava.plans.unpaid_decision import NOTICE
from ava_client.payments import DecisionJson, PlanRequestJson
from bot.plan_lines import returned_text, written_day
from bot.telegram_plan_lines import approved_text, rejected_text, undone_text
from web.routes.payments import told_text

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.payments import FAKE_ACCOUNT, FAKE_NUMBER, bring_to
from ..support.plan_web import SIGN_UP, TELEGRAM_ID, PlanPage, plan_page
from ..support.plans import move_join_day
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, web_for

FORBIDDEN = 403
UNPROCESSABLE = 422
LIST = "/api/admin/payments"
PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
THEIR_ZONE = UTC  # ready_person sets none, and the table's own is UTC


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
        listed = await payments.console.browser.get("/api/admin/payments?view=all")
    assert [item["request"]["request_id"] for item in listed.json()["items"]] == [
        payments.request_id
    ]
    assert listed.json()["pay_to"]["number"] == FAKE_NUMBER
    assert "no-store" in listed.headers["cache-control"]


async def test_the_filters_reach_ava_and_narrow_the_list_together(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        console = payments.console.browser
        unpaid = {"view": "all", "status": "waiting_payment"}
        waiting = await console.get(LIST, params={**unpaid, "channel": "telegram"})
        none_active = await console.get(LIST, params={"view": "all", "status": "active"})
        not_on_web = await console.get(LIST, params={**unpaid, "channel": "web"})
    assert [item["request"]["request_id"] for item in waiting.json()["items"]] == [
        payments.request_id
    ]
    assert none_active.json()["items"] == not_on_web.json()["items"] == []


async def test_a_status_without_view_all_is_refused_as_ava_refuses_it(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        refused = await payments.console.browser.get("/api/admin/payments?status=active")
        unknown = await payments.console.browser.get("/api/admin/payments?view=all&when=someday")
    assert (refused.status_code, unknown.status_code) == (UNPROCESSABLE, UNPROCESSABLE)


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


async def test_the_menu_counts_the_proofs_that_wait_for_the_admin_only(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        counted = "/api/admin/payments/waiting-proofs"
        before = await payments.console.browser.get(counted)
        await payments.send_proof()
        after = await payments.console.browser.get(counted)
        await payments.decide("approve")
        decided = await payments.console.browser.get(counted)
        asked_by_payer = await payments.page.web.browser.get(counted)
    assert [answer.json() for answer in (before, after, decided)] == [
        {"waiting": 0},
        {"waiting": 1},
        {"waiting": 0},
    ]
    assert asked_by_payer.status_code == FORBIDDEN


async def test_the_admin_reads_each_months_income_never_cached_and_the_payer_cannot(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.send_proof()
        approved = await payments.decide("approve")
        read = await payments.console.browser.get("/api/admin/payments/income")
        asked_by_payer = await payments.page.web.browser.get("/api/admin/payments/income")
    [month] = read.json()["months"]
    assert (month["payments"], month["amount_minor"]) == (1, approved["amount_minor"])
    assert "no-store" in read.headers["cache-control"]
    assert asked_by_payer.status_code == FORBIDDEN


async def test_the_income_file_downloads_with_its_names_never_cached(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.send_proof()
        await payments.decide("approve")
        downloaded = await payments.console.browser.get("/api/admin/payments/income.csv")
        asked_by_payer = await payments.page.web.browser.get("/api/admin/payments/income.csv")
    assert downloaded.headers["content-disposition"].startswith("attachment")
    assert "no-store" in downloaded.headers["cache-control"]
    assert downloaded.content.decode("utf-8-sig").startswith("approved_on,code,tag")
    assert asked_by_payer.status_code == FORBIDDEN


async def test_setujui_gives_the_payer_a_code_and_the_admins_answer_holds_none(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        approved = await payments.decide("approve")
        shown = await payments.page.read()
    assert (approved["state"], approved["code"]) == ("approved", None)  # bug 176
    assert shown.json()["request"]["code"] is not None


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


async def test_setujui_tells_the_payer_on_telegram_once_and_never_the_code(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        approved = await payments.decide("approve")
        again = await payments.console.browser.post(
            f"/api/admin/payments/{payments.request_id}/approve",
            headers=payments.console.change_headers(),
        )
        code = (await payments.page.read()).json()["request"]["code"]
    [(told_to, text)] = payments.console.told
    assert told_to == TELEGRAM_ID
    days = (str(approved["starts_by"]), str(approved["active_until"]))
    assert text == approved_text("id", *days)
    assert str(code) not in text
    assert again.status_code == 200  # Ava answers it again, naming nobody to tell


async def test_tolak_tells_the_payer_on_telegram_to_see_why_on_the_web(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.send_proof()
        await payments.decide("reject", {"reason": "Jumlahnya kurang"})
    assert payments.console.told == [(TELEGRAM_ID, rejected_text("id"))]


async def test_a_frozen_payer_reads_the_new_deletion_day_on_telegram(
    databases: Databases, tmp_path: Path
) -> None:
    """After Tolak and after Batalkan: 7 days from now, as they froze long ago (D160)."""
    async with desk(databases, tmp_path) as payments:
        await move_join_day(databases, payments.page.payer.user_id, PAST_THE_FREE_MONTH)
        await payments.send_proof()
        await payments.decide("reject", {"reason": "Jumlahnya kurang"})
        await payments.decide("approve")
        await payments.decide("undo")
    day = (datetime.now(THEIR_ZONE).date() + NOTICE).isoformat()
    rejected, _, undone = (text for _, text in payments.console.told)
    assert (rejected, undone) == (rejected_text("id", day), undone_text("id", day))
    assert f"dihapus {written_day(day, 'id')}" in rejected


async def test_batalkan_and_dikembalikan_each_tell_the_payer_on_telegram_once(
    databases: Databases, tmp_path: Path
) -> None:
    async with desk(databases, tmp_path) as payments:
        await payments.decide("approve")
        payments.console.told.clear()
        for action in ("undo", "undo", "returned", "returned"):
            await payments.decide(action)
    today = admins_day(datetime.now(UTC)).isoformat()
    assert payments.console.told == [
        (TELEGRAM_ID, undone_text("id")),
        (TELEGRAM_ID, returned_text("id", 3, today)),
    ]


def test_dikembalikan_is_told_with_the_day_in_jakarta_and_never_without_one() -> None:
    request: PlanRequestJson = {
        "request_id": "request-1",
        "plan": "pribadi",
        "months": 1,
        "amount_minor": 40000,
        "currency": "IDR",
        "state": "approved",
        "created_at": "2027-01-09T08:00:00Z",
        "reject_reason": "Jumlahnya kurang",
        "code": "12345",
        "starts_by": "2027-01-13",
        "first_day": None,
        "active_until": "2027-02-12",
        "returned_at": None,
        "proofs_left": 3,
    }
    decided: DecisionJson = {
        "request": request,
        "telegram_user_id": TELEGRAM_ID,
        "language": "id",
        "deleted_on": None,
        "is_opened": False,
    }
    assert told_text("returned", decided) is None
    request["returned_at"] = "2027-02-01T18:00:00Z"
    assert told_text("returned", decided) == returned_text("id", 1, "2027-02-02")


@pytest.mark.parametrize("is_approved", [True, False])
async def test_the_delete_question_can_ask_whether_a_payments_record_stays(
    databases: Databases, tmp_path: Path, is_approved: bool
) -> None:
    async with plan_page(databases, tmp_path) as page:
        state = RequestState.APPROVED if is_approved else RequestState.PROOF_SENT
        await bring_to(page.ava, page.payer, state)
        answer = await page.web.browser.get("/api/deletion")
    assert answer.json() == {"delete_after": None, "keeps_payment_records": is_approved}
