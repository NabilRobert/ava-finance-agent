"""Shared test setup: a fresh migrated Postgres per test, and a fresh warehouse.

Adapted from the finance tracker's conftest (whatsapp-finance-tracker,
tests/conftest.py at 254365c). Database tests use a local postgres:16 (see the
README) or $AVA_TEST_ADMIN_URL. With no server they skip with a message; CI
sets AVA_REQUIRE_DB=1, which turns the skip into a failure, so a missing
database can't pass CI silently.

One database is migrated once per run and used as a template, so each test
gets its own copy in milliseconds and tests can't see each other's rows.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from pipeline.ingest.run import IngestTarget
from pipeline.ingest.warehouse import open_warehouse

from .support.environment import restore_environment, stop_loading_dotenv, stop_reading_dotenv
from .support.spans import EXPORTER

# The marts' pseudonym key has no default (transform/macros/owner_key.sql); the tests set
# one for their synthetic data, unless the run already has its own.
os.environ.setdefault("AVA_OWNER_PSEUDONYM_KEY", "test-pseudonym-key")

# A checkout's real .env never reaches a test (bug 123, tests/support/environment.py): the
# settings classes stop reading it, load_dotenv loads nothing (dbt and Inspect call it), and
# each test starts and ends with the environment as it was here. Taken now, before
# collection imports dbt, which loads a .env on import.
stop_reading_dotenv()
stop_loading_dotenv()
ENVIRONMENT_AT_START = dict(os.environ)

ADMIN_URL_ENV = "AVA_TEST_ADMIN_URL"
REQUIRE_DB_ENV = "AVA_REQUIRE_DB"
DEFAULT_ADMIN_URL = "postgresql://postgres@127.0.0.1:55450/postgres"
CONNECT_TIMEOUT_SECONDS = 3
REPO_ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def environment_as_at_start() -> Iterator[None]:
    """What a library's load_dotenv or a test's own write added goes before and after it."""
    restore_environment(ENVIRONMENT_AT_START)
    yield
    restore_environment(ENVIRONMENT_AT_START)


@pytest.fixture
def away_from_the_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """For tests that run Inspect or dbt: their find_dotenv looks up from the working folder,
    so from a temporary one it finds no .env, not even for the test's own length."""
    monkeypatch.chdir(tmp_path)


def _admin_url() -> str:
    return os.environ.get(ADMIN_URL_ENV, DEFAULT_ADMIN_URL)


def database_url(role: str, database: str) -> str:
    """The admin URL's host, for another role and database. The test server trusts local logins."""
    host = _admin_url().split("@", 1)[1].rsplit("/", 1)[0]
    return f"postgresql+asyncpg://{role}@{host}/{database}"


async def run_as_admin(*statements: str, database: str | None = None) -> None:
    """Runs outside a transaction, because CREATE DATABASE needs that."""
    url = _admin_url().replace("postgresql://", "postgresql+asyncpg://", 1)
    if database is not None:
        url = url.rsplit("/", 1)[0] + f"/{database}"
    engine = create_async_engine(
        url,
        isolation_level="AUTOCOMMIT",
        connect_args={"timeout": CONNECT_TIMEOUT_SECONDS},
    )
    try:
        async with engine.connect() as connection:
            for statement in statements:
                await connection.execute(text(statement))
    finally:
        await engine.dispose()


def _skip_or_fail(reason: str) -> None:
    message = f"{reason}. Start the test database (see the README), or set {ADMIN_URL_ENV}."
    if os.environ.get(REQUIRE_DB_ENV) == "1":
        pytest.fail(message)
    pytest.skip(message)


@pytest.fixture(scope="session")
def template_database() -> Iterator[str]:
    name = f"ava_template_{uuid.uuid4().hex[:8]}"
    roles_sql = (REPO_ROOT / "ops" / "db" / "roles.sql").read_text(encoding="utf-8")
    try:
        asyncio.run(run_as_admin(roles_sql, f'CREATE DATABASE "{name}" OWNER ava_owner'))
    except (OSError, TimeoutError, DBAPIError, OperationalError) as error:
        _skip_or_fail(f"no test Postgres at {_admin_url()} ({type(error).__name__})")
    extensions_sql = (REPO_ROOT / "ops" / "db" / "extensions.sql").read_text(encoding="utf-8")
    asyncio.run(run_as_admin(extensions_sql, database=name))
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    command.upgrade(config, "head")
    try:
        yield name
    finally:
        asyncio.run(run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


@dataclass(frozen=True)
class Databases:
    """One test's database, through each login."""

    app: AsyncEngine  # Ava's login, which the generator and the writer use
    pipeline: AsyncEngine  # the read-only login the ingest uses
    owner: AsyncEngine  # sees everything; for checks only


@pytest.fixture
async def databases(template_database: str) -> AsyncIterator[Databases]:
    name = f"ava_test_{uuid.uuid4().hex[:8]}"
    await run_as_admin(f'CREATE DATABASE "{name}" TEMPLATE "{template_database}" OWNER ava_owner')
    engines = Databases(
        app=create_async_engine(database_url("ava_app", name)),
        pipeline=create_async_engine(database_url("ava_pipeline", name)),
        owner=create_async_engine(database_url("ava_owner", name)),
    )
    try:
        yield engines
    finally:
        for engine in (engines.app, engines.pipeline, engines.owner):
            await engine.dispose()
        await run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def warehouse_path(tmp_path: Path) -> Path:
    return tmp_path / "warehouse.duckdb"


@pytest.fixture
def ingest_target(
    databases: Databases, warehouse_path: Path, tmp_path: Path
) -> Iterator[IngestTarget]:
    """An ingest from this test's database into a fresh warehouse and lake."""
    warehouse = open_warehouse(warehouse_path)
    try:
        yield IngestTarget(
            source=databases.pipeline, warehouse=warehouse, lake_dir=tmp_path / "lake"
        )
    finally:
        warehouse.close()


@pytest.fixture
def spans() -> Iterator[InMemorySpanExporter]:
    """The spans this test finished, read from the run's one in-memory exporter."""
    EXPORTER.clear()
    yield EXPORTER
    EXPORTER.clear()
