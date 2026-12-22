"""The per-person share covers entries too (D65; bug 58): an entry the word lists can't
place costs a categorising call from the same daily slice, so one person writing such
entries stops calling the model at their share, their entries go to Lainnya, and
everyone else can still ask."""

from datetime import UTC, datetime

from sqlalchemy import select

from ava.budget import budget_today, ensure_budget, ensure_fair_share
from ava.metadata.tables import steps
from ava.metadata.vocabulary import StepKind
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client
from tests.support.category_client import FakeCategoriser, draft_entry, services_for

SLICE_IN_CALLS = 4  # today's slice is worth this many categorising calls
MICROUSD_PER_USD = 1_000_000


async def _budget_worth_calls(databases: Databases, calls: int) -> float:
    """A monthly budget whose slice today is worth `calls` categorising calls."""
    someone = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        await draft_entry(client, someone, "zqx gadget 10rb")  # learn what one call costs
    async with databases.owner.connect() as connection:
        one_call = await connection.scalar(
            select(steps.c.estimated_cost_microusd).where(steps.c.step_kind == StepKind.CATEGORISE)
        )
        days_left = (await budget_today(connection, 0, datetime.now(UTC))).days_left
    assert one_call
    return (one_call * calls * days_left + one_call) / MICROUSD_PER_USD


async def test_one_person_s_entries_stop_at_their_share_and_others_can_still_ask(
    databases: Databases,
) -> None:
    budget_usd = await _budget_worth_calls(databases, SLICE_IN_CALLS)
    heavy, someone_else = await add_person(databases.app), await add_person(databases.app)
    model = FakeCategoriser()
    async with ava_client(databases.app, services_for(model, budget_usd)) as client:
        drafts = [await draft_entry(client, heavy, f"zqx gadget{n} 10rb") for n in range(7)]
    assert len(model.asked) <= SLICE_IN_CALLS * 0.25 + 1  # stopped at the share
    assert drafts[-1]["category"] == "Lainnya"  # past it: no model call, the entry still saves
    async with databases.owner.connect() as connection:
        now = datetime.now(UTC)
        await ensure_fair_share(connection, budget_usd, someone_else, now)  # no refusal
        await ensure_budget(connection, budget_usd, now)
