"""The categoriser keeps to the Gratis half too (src/ava/entries/categories.py `_guess`,
D129): once Gratis has spent half of today's slice, a Gratis entry the word lists can't
place goes in Lainnya without a model call, and is still drafted. Pribadi still gets a guess."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from ava.limits.budget import budget_today
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY

from ...conftest import Databases
from ...support.ava_client import ava_client
from ...support.category_client import FakeCategoriser, draft_entry, services_for
from ...support.plans import add_paid_period, person_who_joined, spent_on_a_question

BUDGET_USD = 3.0
STARTED = datetime.now(UTC).date() - timedelta(days=60)
UNPLACED = "zqx qwv 10rb"  # no word list knows it, so only a model could place it


async def _gratis_half_spent(databases: Databases) -> None:
    now = datetime.now(UTC)
    async with databases.app.connect() as connection:
        half = -(-(await budget_today(connection, BUDGET_USD, now)).slice // 2)  # rounded up
    someone = await person_who_joined(databases, now - timedelta(minutes=10))
    await spent_on_a_question(databases, someone, now - timedelta(minutes=1), half)


async def _guessed(databases: Databases, user_id: uuid.UUID) -> tuple[str, list[str]]:
    categoriser = FakeCategoriser("Hiburan")
    services = replace(services_for(categoriser, BUDGET_USD), plans_start_on=STARTED)
    async with ava_client(databases.app, services) as client:
        draft = await draft_entry(client, user_id, UNPLACED)
    return str(draft["category"]), categoriser.asked


async def test_past_the_gratis_half_a_gratis_entry_goes_in_lainnya_unasked(
    databases: Databases,
) -> None:
    await _gratis_half_spent(databases)
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))
    assert await _guessed(databases, me) == (DEFAULT_SPENDING_CATEGORY, [])


async def test_past_the_gratis_half_pribadi_still_gets_a_guess(databases: Databases) -> None:
    await _gratis_half_spent(databases)
    paid = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))
    today = datetime.now(UTC).date()
    await add_paid_period(databases, paid, today - timedelta(days=2), today + timedelta(days=28))
    assert (await _guessed(databases, paid))[0] == "Hiburan"
