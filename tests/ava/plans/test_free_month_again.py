"""The admin lets someone have the free month again (src/ava/plans/free_month_again.py, D161):
what they typed leaves the list, and an account it belongs to gets a full month back with all
its identifiers off the list. Paid days are never touched, and nothing typed is logged."""

import base64
import logging
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from ava.content.blocked_tables import free_month_fingerprints
from ava.content.reminder_tables import plan_reminders
from ava.content.tables import users
from ava.deletion.blocked_list import Identifier, IdentifierKind, fingerprint
from ava.plans.free_month_list import free_month_list_key, note_if_free_month_used
from ava.plans.plan_on import plan_on
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import owed_web_reminder

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, admin_headers, ava_client
from ...support.payments import STARTS_ON
from ...support.plans import JAKARTA, add_paid_period
from ...support.whatsapp_people import add_email, connect_directly, ready_person

MASTER = base64.b64decode(MASTER_KEY)
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 in Jakarta
CUT_ON = date(2027, 3, 9)
FULL_MONTH_ENDS_ON = date(2027, 4, 9)  # a month from 10 March, the day they joined
TELEGRAM_ID = 555_282
WHATSAPP_ID = "282000111222333@lid"  # most chats: an id that is not the number
PHONE = "628120000282"
EMAIL = "contoh282@example.com"
REMOVALS = "/v1/admin/free-month-list/removals"
THEIRS = [
    Identifier(IdentifierKind.TELEGRAM, str(TELEGRAM_ID)),
    Identifier(IdentifierKind.WHATSAPP, WHATSAPP_ID),
    Identifier(IdentifierKind.PHONE, PHONE),
    Identifier(IdentifierKind.EMAIL, EMAIL),
]
SOMEONE_ELSES = Identifier(IdentifierKind.TELEGRAM, "777000777")


async def _list_all(databases: Databases, *identifiers: Identifier) -> None:
    key = free_month_list_key(MASTER)
    async with databases.owner.begin() as connection:
        for each in identifiers:
            await connection.execute(
                free_month_fingerprints.insert().values(
                    fingerprint=fingerprint(key, each),
                    identifier_kind=each.kind.value,
                    listed_on=CUT_ON,
                )
            )


async def _caught(databases: Databases, cut_on: date | None = CUT_ON) -> uuid.UUID:
    """Someone with Telegram, WhatsApp and an email, all listed, who joined at NOW."""
    user_id = await ready_person(databases.app, telegram_user_id=TELEGRAM_ID)
    await connect_directly(databases.app, user_id, WHATSAPP_ID, PHONE)
    await add_email(databases.app, user_id, EMAIL)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(created_at=NOW, time_zone=JAKARTA, free_month_ends_on=cut_on)
        )
    await _list_all(databases, *THEIRS, SOMEONE_ELSES)
    return user_id


async def _removed(databases: Databases, typed: str) -> dict[str, object]:
    async with ava_client(databases.app) as client:
        answer = await client.post(REMOVALS, json={"identifier": typed}, headers=admin_headers())
    assert answer.status_code == 200
    return answer.json()


async def _listed(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        count = select(func.count()).select_from(free_month_fingerprints)
        return await connection.scalar(count) or 0


async def _plan(databases: Databases, user_id: uuid.UUID) -> tuple[str, date | None]:
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, NOW, STARTS_ON)
    assert today is not None
    return today.reason, today.ends_on


@pytest.mark.parametrize(
    "typed", [str(TELEGRAM_ID), "+62 812-0000-282", WHATSAPP_ID, "Contoh282@Example.com"]
)
async def test_any_identifier_of_an_account_gives_it_a_full_month(
    databases: Databases, typed: str
) -> None:
    user_id = await _caught(databases)
    assert await _plan(databases, user_id) == ("grace", CUT_ON)
    assert await _removed(databases, typed) == {"removed": len(THEIRS), "account": "changed"}
    assert await _plan(databases, user_id) == ("free_month", FULL_MONTH_ENDS_ON)
    assert await _listed(databases) == 1  # someone else's stays


async def test_a_chat_connected_later_does_not_cut_the_month_again(databases: Databases) -> None:
    user_id = await _caught(databases)
    await _removed(databases, str(TELEGRAM_ID))
    async with databases.app.begin() as connection:
        assert not await note_if_free_month_used(connection, MASTER, user_id, NOW)
    assert await _plan(databases, user_id) == ("free_month", FULL_MONTH_ENDS_ON)


async def test_without_an_account_only_what_was_typed_goes(databases: Databases) -> None:
    await _list_all(databases, *THEIRS)
    assert await _removed(databases, EMAIL) == {"removed": 1, "account": "none"}
    assert await _listed(databases) == len(THEIRS) - 1


async def test_someone_with_paid_days_keeps_them_and_their_month_as_they_are(
    databases: Databases,
) -> None:
    user_id = await _caught(databases)
    await add_paid_period(databases, user_id, date(2027, 3, 10), date(2027, 4, 9))
    before = await _plan(databases, user_id)
    assert await _removed(databases, EMAIL) == {"removed": len(THEIRS), "account": "paid"}
    assert await _plan(databases, user_id) == before == ("paid", date(2027, 4, 9))
    async with databases.owner.connect() as connection:
        cut_on = await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == user_id)
        )
    assert cut_on == CUT_ON


async def test_an_account_never_cut_is_left_as_it_is(databases: Databases) -> None:
    user_id = await _caught(databases, cut_on=None)
    assert await _removed(databases, EMAIL) == {"removed": len(THEIRS), "account": "unchanged"}
    assert await _plan(databases, user_id) == ("free_month", FULL_MONTH_ENDS_ON)


@pytest.mark.parametrize("typed", ["nobody@example.com", "9" * 40, "tidak ada"])
async def test_what_matches_nobody_changes_nothing(databases: Databases, typed: str) -> None:
    await _caught(databases)
    assert await _removed(databases, typed) == {"removed": 0, "account": "none"}
    assert await _listed(databases) == len(THEIRS) + 1


async def test_a_reminder_of_the_cut_month_is_told_no_more(databases: Databases) -> None:
    user_id = await _caught(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.EXTRA_DAY,
                ends_on=CUT_ON,
                owed_on=NOW.date(),
                owed_at=NOW,
                is_free_month_used=True,
            )
        )
    async with databases.app.connect() as connection:
        assert await owed_web_reminder(connection, user_id, NOW) is not None
    await _removed(databases, EMAIL)
    async with databases.app.connect() as connection:
        later = NOW + timedelta(minutes=1)
        assert await owed_web_reminder(connection, user_id, later) is None


async def test_what_was_typed_is_never_logged(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    await _caught(databases)
    with caplog.at_level(logging.DEBUG):
        await _removed(databases, EMAIL)
    assert "free-month entries" in caplog.text
    assert EMAIL not in caplog.text


@pytest.mark.parametrize(("method", "path"), [("GET", ""), ("POST", "/removals")])
async def test_the_free_month_list_routes_need_the_admin_key(
    databases: Databases, method: str, path: str
) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.request(
            method,
            f"/v1/admin/free-month-list{path}",
            json={"identifier": EMAIL},
            headers={"X-Caller-Key": admin_headers()["X-Caller-Key"]},
        )
    assert answer.status_code == 401
