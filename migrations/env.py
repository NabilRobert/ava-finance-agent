"""Alembic's environment for Ava's database. Adapted from the finance tracker
(whatsapp-finance-tracker, migrations/env.py at 254365c).

It connects as the owner role, through `config.attributes["database_url"]`
when a test passes one, otherwise $AVA_MIGRATOR_DATABASE_URL. Each migration
runs in its own transaction, with short timeouts, so a migration waiting on a
busy table fails fast instead of queueing every query behind it.
"""

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import ava.content.account_tables
import ava.content.agreement_tables
import ava.content.asset_tables
import ava.content.bell_tables
import ava.content.blocked_tables
import ava.content.cache_tables
import ava.content.category_tables
import ava.content.chat_tables
import ava.content.contact_tables
import ava.content.fix_tables
import ava.content.notice_run_tables
import ava.content.payment_tables
import ava.content.plan_tables
import ava.content.reminder_tables
import ava.content.report_tables
import ava.content.sheet_tables
import ava.content.tables
import ava.content.tip_tables
import ava.content.unpaid_tables
import ava.content.username_tables
import ava.content.whatsapp_tables
import ava.metadata.tables  # noqa: F401 -- importing registers the tables
from ava.database.schema import metadata

DATABASE_URL_ENV = "AVA_MIGRATOR_DATABASE_URL"
TIMEOUTS = {"lock_timeout": "5s", "statement_timeout": "60s"}

config = context.config

# From the command line (`alembic upgrade head`, as the server's `migrate` runs it), print
# each migration as it is applied, so a deploy's log shows the head it reached. Tests and
# other callers build their own Config (no cmd_opts) and keep their own logging.
if config.config_file_name and config.cmd_opts is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def database_url() -> str:
    url = config.attributes.get("database_url") or os.environ.get(DATABASE_URL_ENV)
    if not url:
        raise RuntimeError(
            f"{DATABASE_URL_ENV} is not set: add the owner role's database URL to .env"
        )
    return str(url)


def run_with(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=metadata, transaction_per_migration=True
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(database_url(), connect_args={"server_settings": TIMEOUTS})
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_with)
            await connection.commit()
    finally:
        await engine.dispose()


asyncio.run(run_online())
