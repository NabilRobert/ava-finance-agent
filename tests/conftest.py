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
import importlib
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

from ava.entries.file_store import FileStore
from ava.offered_languages import BASE_LANGUAGES, switch_japanese
from bot.language import LANGUAGES, take_offered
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
XDIST_WORKER_ENV = "PYTEST_XDIST_WORKER"  # set by pytest-xdist in each worker process
ROLES_LOCK_KEY = 7_340_001  # any number of our own; only database setup takes this lock
DBT_TARGET_PATH_ENV = "DBT_TARGET_PATH"  # dbt's own variables (dbt --help)
DBT_LOG_PATH_ENV = "DBT_LOG_PATH"


def pytest_configure(config: pytest.Config) -> None:
    """Before any test process collects: Dagster's dbt assets, on import, run `dbt parse` into
    transform/target when the manifest is missing or stale (a fresh CI checkout). Under
    pytest-xdist each worker imports them, and their parses would write the same files at
    once; the controller, which collects nothing, writes them here first, so a worker finds
    them fresh. Workers carry `workerinput`; a run without xdist parses here too, as its own
    collection would."""
    if hasattr(config, "workerinput"):
        return
    importlib.import_module("pipeline.orchestration.assets")


@pytest.fixture(autouse=True)
def environment_as_at_start() -> Iterator[None]:
    """What a library's load_dotenv or a test's own write added goes before and after it."""
    restore_environment(ENVIRONMENT_AT_START)
    yield
    restore_environment(ENVIRONMENT_AT_START)


# The free space every test sees on the files' disk. Receipts are refused below 3 GB free
# (entries/receipt_room.py), so a nearly full laptop made photo tests fail whatever the code.
# The guard's own tests set the floor above this themselves; a test marked real_disk measures.
TEST_FREE_DISK_BYTES = 100 * 1024**3


def _test_free_bytes(_store: FileStore) -> int:
    return TEST_FREE_DISK_BYTES


@pytest.fixture(autouse=True)
def fixed_free_disk(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.node.get_closest_marker("real_disk") is None:
        monkeypatch.setattr(FileStore, "free_bytes", _test_free_bytes)


@pytest.fixture
def japanese_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """AVA_JAPANESE_ON set, for the tests of Japanese: it is switched off, not deleted (D154),
    and these tests keep it working for the day it comes back. Ava reads the setting when an
    app is made; the bot, WhatsApp and the web hold what Ava said, here all three."""
    monkeypatch.setenv("AVA_JAPANESE_ON", "true")
    switch_japanese(True)
    take_offered(LANGUAGES)
    yield
    switch_japanese(False)
    take_offered(BASE_LANGUAGES)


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


def database_name(kind: str) -> str:
    """A database name no other test, worker or run uses. The worker's id (gw0, gw1… under
    pytest-xdist; "main" without it) is only there to tell whose database is whose."""
    worker = os.environ.get(XDIST_WORKER_ENV, "main")
    return f"{kind}_{worker}_{uuid.uuid4().hex[:8]}"


async def create_empty_database(name: str) -> None:
    """The roles, then a database of Ava's owner with its extensions, not yet migrated.

    Roles are the whole server's, not one database's: two workers starting at once on CI's
    fresh server both saw no ava_owner and both created it, and one failed on pg_authid's
    unique name. The lock lines them up; it is the connection's, so it goes when it closes.
    Shared by the pytest workers (the template below) and the e2e stacks (web/e2e/stack.py).
    """
    roles_sql = (REPO_ROOT / "ops" / "db" / "roles.sql").read_text(encoding="utf-8")
    await run_as_admin(
        f"SELECT pg_advisory_lock({ROLES_LOCK_KEY})",
        roles_sql,
        f"SELECT pg_advisory_unlock({ROLES_LOCK_KEY})",
        f'CREATE DATABASE "{name}" OWNER ava_owner',
    )
    extensions_sql = (REPO_ROOT / "ops" / "db" / "extensions.sql").read_text(encoding="utf-8")
    await run_as_admin(extensions_sql, database=name)


def migrate_to_head(name: str) -> None:
    """Alembic runs its own event loop inside upgrade, so call this off any running loop."""
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def template_database() -> Iterator[str]:
    """Made once per session, so once per pytest-xdist worker: each worker copies its own."""
    name = database_name("ava_template")
    try:
        asyncio.run(create_empty_database(name))
    except (OSError, TimeoutError, DBAPIError, OperationalError) as error:
        _skip_or_fail(f"no test Postgres at {_admin_url()} ({type(error).__name__})")
    migrate_to_head(name)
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
    name = database_name("ava_test")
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


@pytest.fixture(scope="session")
def dbt_worker_folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One folder per test process for dbt's target and logs, kept across its tests so dbt's
    partial parse still saves time (a process runs its tests one at a time)."""
    return tmp_path_factory.mktemp("dbt")


@pytest.fixture
def dbt_writes_to_worker_folder(dbt_worker_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """For tests that run dbt: transform/target and transform/logs are one folder for every
    process, and two pytest-xdist workers' dbt runs would write the same manifest and
    partial-parse files at once. These variables override dbt_project.yml's target-path."""
    monkeypatch.setenv(DBT_TARGET_PATH_ENV, str(dbt_worker_folder / "target"))
    monkeypatch.setenv(DBT_LOG_PATH_ENV, str(dbt_worker_folder / "logs"))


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
