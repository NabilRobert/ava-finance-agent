"""What Ava pushes to the chats carries a saved Japanese as English while Japanese is off
(D154, bug 203): the daily summary, a deletion reminder, a payment decision, a plan reminder,
the username question and WhatsApp's owner notice each read the person's language through
offered_languages.handed_out_language. With Japanese on, it is Japanese again; the saved value
never changes. The entry fix and the lost sheet are walked in their own files, which build
them (test_entry_fixes.py, test_sheet_manage.py)."""

import uuid
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.asset_tables import holding_deletions
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.entries.daily_summary import due_summaries
from ava.holdings.deletion import due_reminders
from ava.metadata.vocabulary import AgreementChannel
from ava.offered_languages import switch_japanese
from ava.payments.decisions import approve
from ava.people.username_notices import due_on_telegram
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import due_telegram_reminders
from ava.whatsapp.owner_telegram import owner_telegram

from ..conftest import Databases
from ..support.ava_client import add_person
from ..support.payments import STARTS_ON, add_payer, with_a_proof

NOW = datetime(2026, 12, 7, 17, 2, tzinfo=UTC)  # 00:02 on the 8th in Jakarta
TELEGRAM_ID = 555_203
SOURCE = Path(__file__).parents[2] / "src" / "ava"

type HandedOut = Callable[[Databases, uuid.UUID], Awaitable[str | None]]


@pytest.fixture(params=["off", "on"])
def japanese(request: pytest.FixtureRequest) -> Iterator[str]:
    """The language a person saved as Japanese is handed out in: "en" off, "ja" on."""
    switch_japanese(request.param == "on")
    yield "ja" if request.param == "on" else "en"
    switch_japanese(False)


async def _saved_as_japanese(databases: Databases, user_id: uuid.UUID, **values: object) -> None:
    changes = {"telegram_user_id": TELEGRAM_ID, "language": "ja", "time_zone": "Asia/Jakarta"}
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(**(changes | values))
        )
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )


async def _summary(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.app.begin() as connection:
        due = await due_summaries(connection, NOW, starts_on=None)
    return next(each.language for each in due if each.user_id == user_id)


async def _deletion_reminder(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            holding_deletions.insert().values(user_id=user_id, requested_at=NOW, delete_after=NOW)
        )
    async with databases.app.connect() as connection:
        due = await due_reminders(connection, NOW)
    return next(each.language for each in due if each.user_id == user_id)


async def _plan_reminder(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.app.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.LAST_DAY,
                ends_on=date(2026, 12, 8),
                owed_at=NOW,
                owed_on=NOW.date(),  # any day: this reads only the language
            )
        )
    async with databases.app.connect() as connection:
        due = await due_telegram_reminders(connection, NOW + timedelta(hours=2))
    return next(each.language for each in due if each.reminder.user_id == user_id)


async def _username_question(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(setup_done_at=NOW)
        )
    async with databases.app.connect() as connection:
        due = await due_on_telegram(connection, NOW, starts_on=None)
    return next(each.language for each in due if each.user_id == user_id)


async def _owner_notice(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.app.connect() as connection:
        owner = await owner_telegram(connection, user_id, NOW)
    assert owner is not None
    return owner.language


PUSHES: dict[str, HandedOut] = {
    "summary": _summary,
    "deletion reminder": _deletion_reminder,
    "plan reminder": _plan_reminder,
    "username question": _username_question,
    "owner notice": _owner_notice,
}


@pytest.mark.parametrize("push", PUSHES)
async def test_a_push_hands_out_a_saved_japanese_as_the_switch_says(
    databases: Databases, japanese: str, push: str
) -> None:
    user_id = await add_person(databases.app)
    await _saved_as_japanese(databases, user_id)
    assert await PUSHES[push](databases, user_id) == japanese
    async with databases.owner.connect() as connection:
        saved = await connection.scalar(select(users.c.language).where(users.c.user_id == user_id))
    assert saved == "ja"


async def test_a_payment_decision_tells_a_saved_japanese_as_the_switch_says(
    databases: Databases, japanese: str
) -> None:
    payer = await add_payer(databases)
    await _saved_as_japanese(databases, payer.user_id)
    request = await with_a_proof(databases, payer, NOW)
    async with databases.app.begin() as connection:
        decision = await approve(connection, request.request_id, NOW, STARTS_ON)
    assert decision.language == japanese


def test_no_module_hands_out_a_saved_language_without_the_switch() -> None:
    # A new read of users.language that reaches a chat should use handed_out_language. Left
    # out: counts kept per saved language, the approval update, and reads behind language_of.
    allowed = {
        "agreement/chat_notice.py", "bell/publishing.py", "bell/deliveries.py",
        "plans/plan_emails.py", "people/approvals.py",
        "request/owners.py", "sheet/connect.py", "offered_languages.py",
    }  # fmt: skip
    raw = [
        str(path.relative_to(SOURCE))
        for path in SOURCE.rglob("*.py")
        if "users.c.language" in path.read_text().replace("users.c.language_", "")
    ]
    assert sorted(set(raw) - allowed) == []
