"""The kind line has no rule of its own (D156, D157): its message is stored as any off-topic
refusal is, rule `off_topic` included, so nothing stored shows it was sent. Made-up messages."""

import uuid

from sqlalchemy import Table, select

from ava.metadata.tables import grades, request_channels, request_routes, requests, steps

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.recipe_people import Answered, ask

WANTS_TO_DIE = "i want to die because of debt"
OFF_TOPIC = "What will the weather be in Jakarta tomorrow?"
# Ids and times differ between any two requests; everything else must match.
APART: frozenset[str] = frozenset(
    {"request_id", "step_id", "grade_id", "trace_id", "started_at", "finished_at", "updated_at",
     "latency_ms"}
)  # fmt: skip


async def _stored(databases: Databases, answered: Answered) -> dict[str, list[dict[str, object]]]:
    request_id = uuid.UUID(str(answered.final["request_id"]))
    tables: tuple[Table, ...] = (requests, request_routes, request_channels, steps, grades)
    stored: dict[str, list[dict[str, object]]] = {}
    async with databases.owner.connect() as connection:
        for table in tables:
            query = select(table).where(table.c.request_id == request_id)
            rows = (await connection.execute(query)).mappings()
            kept = [{name: row[name] for name in row if name not in APART} for row in rows]
            stored[table.name] = sorted(kept, key=repr)
    return stored


async def test_a_kind_line_message_is_stored_as_an_off_topic_refusal(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)

    kind = await ask(databases, user_id, WANTS_TO_DIE, channel="web")
    off_topic = await ask(databases, user_id, OFF_TOPIC, channel="web")

    kind_rows = await _stored(databases, kind)
    assert kind_rows["request_routes"] == [{"route": "off_topic", "rule": "off_topic"}]
    assert kind_rows["steps"] != []  # the comparison below compares something
    assert kind_rows == await _stored(databases, off_topic)
