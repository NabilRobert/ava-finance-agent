"""Every Ask route can be kept in `request_routes`, as the migrations leave its CHECK.

The route is text with a CHECK listing its values, widened by a migration for each new
route (0070; 0075 for D124's help routes; 0077 for D125's plain_question; 0085 for D147's
plan_question). Two branches can widen it at once, and a migration that forgets the other's
routes would refuse them. This fails in CI if any Route value is refused by the migrated
table.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import insert

from ava.metadata.tables import request_routes, requests
from ava.metadata.vocabulary import Route

from ..conftest import Databases

_NOW = datetime(2026, 12, 27, tzinfo=UTC)


async def test_the_migrated_table_accepts_every_route(databases: Databases) -> None:
    async with databases.owner.begin() as connection:
        for route in Route:
            request_id = uuid.uuid4()
            await connection.execute(
                insert(requests).values(
                    request_id=request_id, kind="ask", status="succeeded",
                    started_at=_NOW, schema_version=1, updated_at=_NOW,
                )
            )  # fmt: skip
            await connection.execute(
                insert(request_routes).values(request_id=request_id, route=route)
            )
