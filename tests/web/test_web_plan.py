"""The Paket page's routes on the web back end (D135): they pass the signed-in person's own
request to Ava and back, with Ava's no-store kept so the bank details are never cached; they
answer 404 while plans are off; and Aktifkan never carries typed digits. The account to pay
to is part P's made-up sample, set here, so a developer's .env can't reach it."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from ava.content.reminder_tables import plan_reminders
from ava.entries.files import MAX_FILE_BYTES
from ava.payments.setup import PaymentsSetup

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.payments import FAKE_NUMBER, approved
from ..support.plan_web import SIGN_UP, PlanPage, plan_page
from ..support.plans import JAKARTA, add_paid_period

OK = 200
CREATED = 201
NOT_FOUND = 404
PAYLOAD_TOO_LARGE = 413
UNPROCESSABLE = 422
NUMBER_PATH = "/api/plan/contact-number"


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


async def test_the_web_takes_only_the_lengths_ava_sells_and_shows_them_all(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        two_months = await page.post("/api/plan/request", {"plan": "pribadi", "months": 2})
        shown = await page.read()
    assert two_months.status_code == UNPROCESSABLE
    assert shown.json()["request"] is None  # nothing was opened
    assert [choice["months"] for choice in shown.json()["choices"]] == [1, 3, 6, 12]


async def test_paket_shows_the_signed_in_persons_own_plan_and_every_plan(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        shown = await page.web.browser.get("/api/plan")
    # Joined after the start: their own free month of Pribadi, the one plan there is (D160).
    assert (shown.json()["plan"], shown.json()["reason"]) == ("pribadi", "free_month")
    assert [plan["name"] for plan in shown.json()["plans"]] == ["pribadi"]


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


async def _sent_a_proof(page: PlanPage) -> None:
    await page.post("/api/plan/request", SIGN_UP)
    files = {"file": ("bukti.jpg", jpeg(800, 600), "image/jpeg")}
    await page.web.browser.post(
        "/api/plan/request/proofs", files=files, headers=page.web.change_headers()
    )


async def test_a_person_sees_their_own_payments_never_cached_and_without_the_bank(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await _sent_a_proof(page)
        listed = await page.web.browser.get("/api/plan/payments")
    [payment] = listed.json()["items"]
    assert (payment["state"], payment["months"], len(payment["proofs"])) == ("proof_sent", 3, 1)
    assert "no-store" in listed.headers["cache-control"]
    assert FAKE_NUMBER not in listed.text


async def test_older_payments_are_asked_for_after_the_last_one_shown(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await _sent_a_proof(page)
        newest = (await page.web.browser.get("/api/plan/payments")).json()["items"][0]
        older = await page.web.browser.get(
            "/api/plan/payments", params={"before": newest["request_id"]}
        )
    assert older.json() == {"items": [], "next": None}


async def test_a_person_opens_their_own_photo_proof_in_the_page(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await _sent_a_proof(page)
        [payment] = (await page.web.browser.get("/api/plan/payments")).json()["items"]
        [proof] = payment["proofs"]
        path = f"/api/plan/payments/{payment['request_id']}/proofs/{proof['proof_id']}"
        opened = await page.web.browser.get(path)
        missing = await page.web.browser.get(
            f"/api/plan/payments/{payment['request_id']}/proofs/{uuid.uuid4()}"
        )
    assert opened.status_code == OK
    assert opened.headers["content-type"] == "image/webp"  # Ava keeps photos as WebP
    assert opened.headers["content-disposition"].startswith("inline")
    assert opened.headers["x-content-type-options"] == "nosniff"
    assert missing.status_code == NOT_FOUND


async def test_the_pop_up_shows_the_reminder_owed_until_the_person_closes_it(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        now = datetime.now(UTC)
        today = now.astimezone(ZoneInfo(JAKARTA)).date()
        user_id = page.payer.user_id
        await add_paid_period(databases, user_id, today - timedelta(days=30), today)
        async with databases.owner.begin() as connection:
            await connection.execute(
                plan_reminders.insert().values(
                    user_id=user_id, kind="last_day", ends_on=today, owed_at=now, owed_on=today
                )
            )
        shown = (await page.web.browser.get("/api/plan")).json()["reminder"]
        closed = await page.post(
            "/api/plan/reminder-seen", {"kind": "last_day", "ends_on": today.isoformat()}
        )
        after = (await page.web.browser.get("/api/plan")).json()["reminder"]
    assert (shown["kind"], shown["ends_on"]) == ("last_day", today.isoformat())
    assert (closed.status_code, after) == (200, None)


async def test_closing_the_pop_up_takes_only_a_reminder_ava_knows(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        refused = await page.post(
            "/api/plan/reminder-seen", {"kind": "next_week", "ends_on": "2027-01-31"}
        )
    assert refused.status_code == 422


async def test_the_contact_number_is_saved_and_removed_as_their_own_and_never_cached(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        browser, headers = page.web.browser, page.web.change_headers()
        saved = await browser.put(NUMBER_PATH, json={"number": "0812 0000 0002"}, headers=headers)
        assert (await page.read()).json()["contact_number"] == "+6281200000002"
        removed = await browser.delete(NUMBER_PATH, headers=headers)
        assert (await page.read()).json()["contact_number"] is None
        without_token = await browser.put(NUMBER_PATH, json={"number": "0812 0000 0003"})
    assert (saved.status_code, removed.status_code, without_token.status_code) == (OK, OK, 403)
    assert "no-store" in saved.headers["cache-control"]
