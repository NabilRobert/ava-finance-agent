"""Every code rule (D157) can be kept, in `request_routes.rule` and in `code_rule_switches`,
as the migrations leave their CHECKs: 0092 writes the list out, so a rule added to the enum
without a migration fails here."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import insert

from ava.metadata.code_rules import CodeRule
from ava.metadata.tables import code_rule_switches, request_routes, requests

from ..conftest import Databases

_NOW = datetime(2026, 12, 30, tzinfo=UTC)


async def test_the_migrated_tables_accept_every_rule(databases: Databases) -> None:
    async with databases.owner.begin() as connection:
        for rule in CodeRule:
            request_id = uuid.uuid4()
            await connection.execute(
                insert(requests).values(
                    request_id=request_id, kind="ask", status="succeeded",
                    started_at=_NOW, schema_version=1, updated_at=_NOW,
                )
            )  # fmt: skip
            await connection.execute(
                insert(request_routes).values(request_id=request_id, route="agent", rule=rule)
            )
            await connection.execute(
                insert(code_rule_switches).values(
                    rule=rule, is_off=False, is_alerted=False, changed_at=_NOW,
                    changed_by="watch", answers=0, failed_checks=0, thumbs_down=0, people=0,
                )
            )  # fmt: skip
