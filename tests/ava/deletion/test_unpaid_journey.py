"""One person from frozen to deleted (D160), through every part that names the day or acts on
it: a frozen reply, a payment turned down, a reply with the later day, the last warning, and the
deletion on exactly that day. Made-up person in a throwaway database."""

import uuid
from datetime import date, timedelta
from pathlib import Path

from ava.agreement import CURRENT_VERSION
from ava.payments.vocabulary import RequestState
from ava.plans.named_days import NamedDays, named_days_of
from ava.plans.unpaid_decision import DayTold
from ava.plans.unpaid_facts import record_day_told

from ...conftest import Databases
from ...support.last_warnings import LastWarnings
from ...support.payments import add_telegram
from ...support.unpaid import DELETED_ON, STARTS_ON, add_request, noon, unpaid_person
from ...support.unpaid_runs import Runs

FROZEN_ON = date(2027, 3, 8)
TURNED_DOWN_ON = date(2027, 4, 2)
LATER_DAY = TURNED_DOWN_ON + timedelta(days=7)
A_DAY = timedelta(days=1)


async def _reply_names(databases: Databases, user_id: uuid.UUID, day: date) -> date | None:
    """They write, and the frozen reply reaches them; the day it names."""
    now = noon(day)
    async with databases.app.begin() as connection:
        days = await named_days_of(connection, user_id, now, STARTS_ON)
        assert isinstance(days, NamedDays)
        if days.deleted_on is not None:
            told = DayTold(now, days.deleted_on, False, turned_down_at=days.turned_down_at)
            await record_day_told(connection, user_id, told)
    return days.deleted_on


async def test_from_frozen_to_deleted_every_text_names_the_day_the_job_keeps(
    databases: Databases, tmp_path: Path
) -> None:
    runs = Runs(databases, tmp_path)
    user_id = await unpaid_person(databases, is_warned=False)
    await add_telegram(databases, user_id, "Contoh Orang", CURRENT_VERSION)
    warnings = LastWarnings(databases, user_id)
    await runs.on(FROZEN_ON)

    assert await _reply_names(databases, user_id, FROZEN_ON) == DELETED_ON

    await add_request(databases, user_id, RequestState.REJECTED, TURNED_DOWN_ON)
    assert await _reply_names(databases, user_id, TURNED_DOWN_ON) == LATER_DAY

    assert await warnings.reach_telegram(TURNED_DOWN_ON) == LATER_DAY

    for day in (DELETED_ON, LATER_DAY - A_DAY):
        assert (await runs.on(day)).deleted == 0
        assert await _reply_names(databases, user_id, day) == LATER_DAY
    assert (await runs.on(LATER_DAY)).deleted == 1
    assert not await runs.has(user_id)
