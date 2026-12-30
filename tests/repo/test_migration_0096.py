"""Migration 0096 (D160): up, rows that still say 'gratis' go (a paid period, a request, a kept
payment of nothing) and Pribadi's stay, and 'gratis' is refused from then on; a kept payment
for Gratis that holds money stops the upgrade instead; down, 'gratis' is allowed again."""

import asyncio
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from ..conftest import REPO_ROOT, database_url, run_as_admin

PERSON = uuid.uuid4()
ADD_PERSON = "INSERT INTO users (user_id, created_at) VALUES (:person, now())"
ADD_PERIOD = (
    "INSERT INTO paid_periods (period_id, user_id, plan, first_day, last_day, created_at) "
    "VALUES (gen_random_uuid(), :person, :plan, '2027-03-01', '2027-03-31', now())"
)
ADD_REQUEST = (
    "INSERT INTO payment_requests "
    "(request_id, user_id, plan, months, amount_minor, currency, state, created_at) "
    "VALUES (gen_random_uuid(), :person, :plan, 1, 40000, 'IDR', 'cancelled', now())"
)  # closed, since one person has at most one open request
ADD_KEPT = (
    "INSERT INTO kept_payments "
    "(request_id, approved_at, code, plan, months, amount_minor, currency, deleted_on) "
    "VALUES (gen_random_uuid(), now(), '12345', :plan, 1, :amount, 'IDR', '2027-03-10')"
)
PLANS_LEFT = (
    "SELECT string_agg(plan, ',' ORDER BY plan) FROM ("
    " SELECT plan FROM paid_periods UNION ALL SELECT plan FROM payment_requests"
    " UNION ALL SELECT plan FROM kept_payments) AS every_plan"
)


async def _run(database: str, statement: str, values: dict[str, object]) -> object:
    engine = create_async_engine(database_url("ava_owner", database))
    try:
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), values)
            return result.scalar() if result.returns_rows else None
    finally:
        await engine.dispose()


class _Database:
    """A throwaway copy of the template, migrated to 0095 with one person in it."""

    def __init__(self, template: str) -> None:
        self.name = f"ava_0096_{uuid.uuid4().hex[:8]}"
        create = f'CREATE DATABASE "{self.name}" TEMPLATE "{template}" OWNER ava_owner'
        asyncio.run(run_as_admin(create))
        self.config = Config(str(REPO_ROOT / "alembic.ini"))
        self.config.attributes["database_url"] = database_url("ava_owner", self.name)
        command.downgrade(self.config, "0095")
        self.run(ADD_PERSON)

    def run(self, statement: str, **values: object) -> object:
        return asyncio.run(_run(self.name, statement, {"person": PERSON, **values}))

    def add_rows(self, plan: str, kept_amount: int) -> None:
        self.run(ADD_PERIOD, plan=plan)
        self.run(ADD_REQUEST, plan=plan)
        self.run(ADD_KEPT, plan=plan, amount=kept_amount)

    def drop(self) -> None:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{self.name}" WITH (FORCE)'))


@pytest.fixture
def migrating(template_database: str) -> Iterator[_Database]:
    made = _Database(template_database)
    yield made
    made.drop()


def test_0096_takes_the_gratis_rows_and_keeps_pribadi_s(migrating: _Database) -> None:
    migrating.add_rows("gratis", kept_amount=0)
    migrating.add_rows("pribadi", kept_amount=40_000)
    command.upgrade(migrating.config, "0096")
    assert migrating.run(PLANS_LEFT) == "pribadi,pribadi,pribadi"


def test_after_0096_a_gratis_row_is_refused(migrating: _Database) -> None:
    command.upgrade(migrating.config, "0096")
    with pytest.raises(IntegrityError):
        migrating.run(ADD_PERIOD, plan="gratis")


def test_a_kept_payment_for_gratis_with_money_stops_0096(migrating: _Database) -> None:
    migrating.add_rows("gratis", kept_amount=40_000)
    with pytest.raises(RuntimeError, match="kept payments for the Gratis plan hold money"):
        command.upgrade(migrating.config, "0096")
    assert migrating.run(PLANS_LEFT) == "gratis,gratis,gratis"  # nothing was deleted


def test_0096_down_allows_gratis_again(migrating: _Database) -> None:
    command.upgrade(migrating.config, "0096")
    command.downgrade(migrating.config, "0095")
    migrating.add_rows("gratis", kept_amount=0)
    assert migrating.run(PLANS_LEFT) == "gratis,gratis,gratis"
