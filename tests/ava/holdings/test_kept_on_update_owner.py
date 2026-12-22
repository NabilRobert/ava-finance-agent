"""An update's card starts from the holding's own kind, and only from the person's own
holding (src/ava/holdings/drafts.py: kept_on_update). Row-level security keeps others out
today; the query names the person too, as every other holding query does."""

from ava.holdings.drafts import kept_on_update
from tests.conftest import Databases
from tests.support.ava_client import add_person
from tests.support.holding_fixtures import add_gold

TEN_GRAMS = 10_000  # milligrams


async def test_another_person_s_holding_gives_an_update_nothing_to_start_from(
    databases: Databases,
) -> None:
    owner_id = await add_person(databases.app)
    asker_id = await add_person(databases.app)
    # The owner role skips row-level security, so the query's own filter is what's tested.
    async with databases.owner.begin() as connection:
        holding_id = await add_gold(connection, owner_id, TEN_GRAMS)
        assert await kept_on_update(connection, asker_id, holding_id) == {}
        assert (await kept_on_update(connection, owner_id, holding_id)).get("kind") == "gold"
