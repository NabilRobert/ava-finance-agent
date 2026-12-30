"""POST /v1/deletion-day/told (src/ava/api/deletion_day.py): a frozen reply that arrived counts as
telling the person the day, but never as the last warning."""

import uuid
from collections.abc import Mapping
from datetime import date

from ava.payments.vocabulary import RequestState
from ava.plans.unpaid_facts import unpaid_facts

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.unpaid import DELETED_ON, STARTS_ON, WARNED_ON, add_request, noon, unpaid_person

NO_CONTENT = 204


async def _tell(databases: Databases, body: Mapping[str, str | None]) -> int:
    async with ava_client(databases.app) as client:
        response = await client.post("/v1/deletion-day/told", json=dict(body), headers=headers())
    return response.status_code


async def _days_told(databases: Databases, user_id: uuid.UUID) -> list[tuple[date, bool]]:
    async with databases.app.connect() as connection:
        facts = await unpaid_facts(connection, user_id, noon(DELETED_ON), STARTS_ON)
    counting = [each for each in facts.days_told if each.turned_down_at == facts.turned_down_at]
    return [(each.named_day, each.is_last_warning) for each in counting]


async def test_a_reply_that_arrived_is_a_day_told_but_not_the_last_warning(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    await add_request(databases, user_id, RequestState.REJECTED, WARNED_ON)
    body = {
        "user_id": str(user_id),
        "deleted_on": DELETED_ON.isoformat(),
        "turned_down_at": noon(WARNED_ON).isoformat(),
    }
    assert await _tell(databases, body) == NO_CONTENT
    assert await _days_told(databases, user_id) == [(DELETED_ON, False)]


async def test_someone_deleted_meanwhile_is_no_failure(databases: Databases) -> None:
    body = {"user_id": str(uuid.uuid4()), "deleted_on": "2027-04-07", "turned_down_at": None}
    assert await _tell(databases, body) == NO_CONTENT


async def test_a_reply_without_a_day_tells_nothing(databases: Databases) -> None:
    body = {"user_id": str(uuid.uuid4()), "deleted_on": None, "turned_down_at": None}
    assert await _tell(databases, body) == 422
