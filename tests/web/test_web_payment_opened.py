"""An approval that opens an account frozen for not paying (D160): Telegram says at once that
it is open and which days the plan runs, with nothing to press, and the bot doesn't say it
again. Without Telegram the notice stays owed."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import update

from ava.content.tables import users
from ava.plans.plan_emails import send_plan_emails
from ava.plans.reminder_reads import due_telegram_reminders, owed_whatsapp_reminder
from ava.signin.email_sender import FakeEmailSender
from bot.plan_chat import opened_text
from bot.plan_lines import written_day
from bot.telegram_plan_lines import approved_text

from ..conftest import Databases
from ..support.payments import STARTS_ON
from ..support.plan_web import SIGN_UP, TELEGRAM_ID, PlanPage, plan_page
from ..support.plans import move_join_day
from ..support.web_harness import ADMIN_TELEGRAM_ID, web_for

PAST_THE_FREE_MONTH = datetime(2026, 10, 2, tzinfo=UTC)  # its free month ended 1 November
type Told = list[tuple[int, str]]


async def _signs_up(page: PlanPage) -> str:
    signed_up = await page.post("/api/plan/request", SIGN_UP)
    return signed_up.json()["request_id"]


async def _approve(page: PlanPage, request_id: str) -> tuple[Told, dict[str, str]]:
    """The admin's Setujui: who was told what, and the approved request."""
    async with web_for(page.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        path = f"/api/admin/payments/{request_id}/approve"
        decided = await console.browser.post(path, headers=console.change_headers())
        assert decided.status_code == 200, decided.text
        return list(console.told), decided.json()["request"]


async def test_a_frozen_payer_reads_that_it_is_open_now_and_the_bot_does_not_repeat_it(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        await move_join_day(databases, page.payer.user_id, PAST_THE_FREE_MONTH)
        told, request = await _approve(page, await _signs_up(page))
    days = request["first_day"], request["active_until"]
    assert told == [(TELEGRAM_ID, opened_text("id", *days))]
    first_day, last_day = (written_day(day, "id") for day in days)
    assert f"berjalan dari {first_day} sampai {last_day}" in told[0][1]
    async with databases.app.connect() as connection:
        assert await due_telegram_reminders(connection, datetime.now(UTC)) == []


async def test_a_payer_whose_account_was_open_is_still_told_to_press_start_now(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        told, request = await _approve(page, await _signs_up(page))
    assert told == [
        (TELEGRAM_ID, approved_text("id", request["starts_by"], request["active_until"]))
    ]


async def test_a_frozen_payer_without_telegram_is_still_owed_the_notice(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        user_id = page.payer.user_id
        await move_join_day(databases, user_id, PAST_THE_FREE_MONTH)
        request_id = await _signs_up(page)
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(users).where(users.c.user_id == user_id).values(telegram_user_id=None)
            )
        told, _ = await _approve(page, request_id)
    assert told == []
    async with databases.app.connect() as connection:
        owed = await owed_whatsapp_reminder(connection, user_id, datetime.now(UTC))
    assert owed is not None and owed.kind == "active_again"


async def test_an_opened_account_hears_it_once_on_telegram_and_once_by_email(
    databases: Databases, tmp_path: Path
) -> None:
    """Bug 281 with the Telegram words: one message and one email, both "active again"."""
    async with plan_page(databases, tmp_path) as page:
        await move_join_day(databases, page.payer.user_id, PAST_THE_FREE_MONTH)
        told, request = await _approve(page, await _signs_up(page))
    assert told == [(TELEGRAM_ID, opened_text("id", request["first_day"], request["active_until"]))]
    sender = FakeEmailSender()
    await send_plan_emails(databases.app, sender, STARTS_ON, datetime.now(UTC))
    address = f"{page.payer.user_id.hex}@example.test"
    assert [email.kind for email in sender.planned if email.to == address] == ["active_again"]
