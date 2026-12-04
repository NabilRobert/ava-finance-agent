"""A throwaway, migrated Ava database for the benchmarks, on the local test Postgres.

The same steps as the tests' template database (tests/conftest.py): the roles, the
extensions, then `alembic upgrade head` as the owner role. The test server trusts local
logins, so no password is involved. The database is dropped when the block ends.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ADMIN_URL = os.environ.get("AVA_TEST_ADMIN_URL", "postgresql://postgres@127.0.0.1:55450/postgres")
REPO_ROOT = Path(__file__).resolve().parent.parent


def role_url(role: str, database: str) -> str:
    host = ADMIN_URL.split("@", 1)[1].rsplit("/", 1)[0]
    return f"postgresql+asyncpg://{role}@{host}/{database}"


async def _as_admin(*statements: str, database: str = "postgres") -> None:
    url = ADMIN_URL.replace("postgresql://", "postgresql+asyncpg://", 1).rsplit("/", 1)[0]
    engine = create_async_engine(f"{url}/{database}", isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            for statement in statements:
                await connection.execute(text(statement))
    finally:
        await engine.dispose()


@asynccontextmanager
async def benchmark_database(prefix: str) -> AsyncIterator[str]:
    """Yields the new database's name."""
    name = f"{prefix}_{uuid.uuid4().hex[:8]}"
    roles = (REPO_ROOT / "ops" / "db" / "roles.sql").read_text(encoding="utf-8")
    extensions = (REPO_ROOT / "ops" / "db" / "extensions.sql").read_text(encoding="utf-8")
    await _as_admin(roles, f'CREATE DATABASE "{name}" OWNER ava_owner')
    try:
        await _as_admin(extensions, database=name)
        config = Config(str(REPO_ROOT / "alembic.ini"))
        config.attributes["database_url"] = role_url("ava_owner", name)
        await asyncio.to_thread(command.upgrade, config, "head")
        yield name
    finally:
        await _as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
