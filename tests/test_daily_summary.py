"""The daily summary on Ava's side (D42): who is due, what their day adds up to, and the
settings the web changes. The bot's side is in test_bot_summary.py."""

import uuid
from datetime import UTC, date, datetime, time

from sqlalchemy import select, update

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import ledger_entries, users
from ava.entries.daily_summary import (
    DaySummary,
    covered_day,
    due_summaries,
    mark_sent,
    preview_summary,
)
from ava.metadata.vocabulary import AgreementChannel
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, ava_client

CALLER = {"X-Caller-Key": CALLER_KEY}
JAKARTA_SECOND_MINUTE = datetime(2026, 12, 7, 17, 2, tzinfo=UTC)  # 00:02 on the 8th in Jakarta
YESTERDAY = date(2026, 12, 7)


async def _person(databases: Databases, **values: object) -> uuid.UUID:
    """An approved person on Telegram, in Jakarta, who accepted the terms."""
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        changes = {"telegram_user_id": int(uuid.uuid4().int % 10**9), "time_zone": "Asia/Jakarta"}
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(**(changes | values))
        )
        await record_acceptance(
            connection, user_id, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
        )
    return user_id


async def _entry(databases: Databases, user_id: uuid.UUID | None, **values: object) -> None:
    row = {
        "entry_id": uuid.uuid4(),
        "user_id": user_id,
        "transaction_name": "kopi",
        "amount_minor": 35_000,
        "currency": "IDR",
        "occurred_on": YESTERDAY,
        "direction": "spending",
        "category": "Makan",
    }
    async with databases.owner.begin() as connection:
        await connection.execute(ledger_entries.insert().values(**(row | values)))


async def _due(databases: Databases, now: datetime = JAKARTA_SECOND_MINUTE) -> list[DaySummary]:
    async with databases.app.begin() as connection:
        return await due_summaries(connection, now)


def test_a_morning_time_covers_the_day_before_and_an_evening_time_the_same_day() -> None:
    evening = datetime(2026, 12, 8, 21, 30)
    assert covered_day(datetime(2026, 12, 8, 0, 1), time(0, 1)) == YESTERDAY
    assert covered_day(datetime(2026, 12, 8, 0, 0), time(0, 1)) is None
    assert covered_day(evening, time(21, 0)) == date(2026, 12, 8)


async def test_the_summary_adds_up_only_the_persons_own_entries_of_that_day(
    databases: Databases,
) -> None:
    me = await _person(databases)
    business = uuid.uuid4()
    await add_person(databases.app, business_id=business)
    await _entry(databases, me)
    await _entry(databases, me, amount_minor=15_000, category="Transport")
    await _entry(databases, me, amount_minor=2_500_000, direction="income", category="Gaji")
    await _entry(databases, me, occurred_on=date(2026, 12, 6))  # the day before: left out
    await _entry(databases, None, business_id=business, amount_minor=9)  # a business's
    [summary] = [each for each in await _due(databases) if each.user_id == me]
    assert (summary.day, summary.is_today, summary.entry_count) == (YESTERDAY, False, 3)
    assert summary.totals == [{"currency": "IDR", "spent_minor": 50_000, "income_minor": 2_500_000}]
    assert [each["category"] for each in summary.top_spending] == ["Makan", "Transport"]


async def test_a_day_with_no_entries_is_still_due_for_its_nudge(databases: Databases) -> None:
    me = await _person(databases)
    [summary] = [each for each in await _due(databases) if each.user_id == me]
    assert (summary.entry_count, summary.totals, summary.top_spending) == (0, [], [])


async def test_a_summary_goes_once_and_never_to_someone_who_turned_it_off(
    databases: Databases,
) -> None:
    sent = await _person(databases)
    switched_off = await _person(databases, summary_enabled=False)
    later = await _person(databases, summary_time=time(9, 0))
    async with databases.app.begin() as connection:
        await mark_sent(connection, sent, YESTERDAY)
    due = {each.user_id for each in await _due(databases)}
    assert not due & {sent, switched_off, later}


async def test_due_summaries_come_a_page_at_a_time_in_the_same_order(
    databases: Databases,
) -> None:
    people = sorted([await _person(databases) for _ in range(3)])
    async with databases.app.begin() as connection:
        first = [each.user_id for each in await due_summaries(connection, JAKARTA_SECOND_MINUTE, 2)]
        again = [each.user_id for each in await due_summaries(connection, JAKARTA_SECOND_MINUTE, 2)]
        for user_id in first:
            await mark_sent(connection, user_id, YESTERDAY)
        rest = [each.user_id for each in await due_summaries(connection, JAKARTA_SECOND_MINUTE, 2)]
    assert first == again == people[:2]
    assert rest == people[2:]


async def test_nobody_gets_one_before_accepting_the_terms(databases: Databases) -> None:
    me = await _person(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            agreement_acceptances.delete().where(agreement_acceptances.c.user_id == me)
        )
    assert me not in {each.user_id for each in await _due(databases)}


async def test_the_settings_change_through_the_api(databases: Databases) -> None:
    me = await _person(databases)
    path = f"/v1/people/{me}/daily-summary"
    async with ava_client(databases.app) as client:
        before = (await client.get(path, headers=CALLER)).json()
        changed = await client.put(path, json={"is_enabled": False, "at": "21:30"}, headers=CALLER)
        refused = await client.put(path, json={"at": "25:00"}, headers=CALLER)
        unknown = await client.get(f"/v1/people/{uuid.uuid4()}/daily-summary", headers=CALLER)
    assert before == {"is_enabled": True, "at": "00:01"}
    assert changed.json() == {"is_enabled": False, "at": "21:30"}
    assert (refused.status_code, unknown.status_code) == (422, 404)


async def test_the_bot_sees_due_summaries_and_marks_them_sent(databases: Databases) -> None:
    me = await _person(databases, summary_time=time(0, 0))
    async with ava_client(databases.app) as client:
        due = (await client.get("/v1/daily-summaries/due", headers=CALLER)).json()["summaries"]
        [mine] = [each for each in due if each["user_id"] == str(me)]
        day = mine["day"]
        await client.post(f"/v1/daily-summaries/{me}/sent", json={"day": day}, headers=CALLER)
        again = (await client.get("/v1/daily-summaries/due", headers=CALLER)).json()["summaries"]
    assert str(me) not in {each["user_id"] for each in again}


async def test_telegrams_language_is_kept_and_not_forgotten(databases: Databases) -> None:
    body = {
        "telegram_user_id": 777001,
        "display_name": "Tester",
        "accepted_version": CURRENT_VERSION,
    }
    async with ava_client(databases.app) as client:
        await client.post("/v1/people/telegram", json=body | {"language": "ja"}, headers=CALLER)
        await client.post("/v1/people/telegram", json=body, headers=CALLER)  # no language
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(
            select(users.c.language).where(users.c.telegram_user_id == 777001)
        )
    assert kept == "ja"


async def test_the_preview_shows_today_so_far_whatever_the_chosen_time(
    databases: Databases,
) -> None:
    me = await _person(databases)  # the default 00:01 would send yesterday's day
    await _entry(databases, me)  # yesterday
    await _entry(databases, me, occurred_on=date(2026, 12, 8), amount_minor=12_000)
    async with databases.app.begin() as connection:
        preview = await preview_summary(connection, me, JAKARTA_SECOND_MINUTE)
    assert (preview.day, preview.is_today, preview.entry_count) == (date(2026, 12, 8), True, 1)
    assert preview.totals == [{"currency": "IDR", "spent_minor": 12_000, "income_minor": 0}]


async def test_the_preview_is_refused_before_the_terms_are_accepted(databases: Databases) -> None:
    newcomer = await _person(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            agreement_acceptances.delete().where(agreement_acceptances.c.user_id == newcomer)
        )
    async with ava_client(databases.app) as client:
        refused = await client.get(f"/v1/people/{newcomer}/daily-summary/preview", headers=CALLER)
    assert (refused.status_code, refused.json()["reason"]) == (403, "agreement_needed")
