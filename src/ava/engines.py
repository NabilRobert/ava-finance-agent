"""The one way Yosan, its jobs, the pipeline and the evals open a database engine.

pool_pre_ping: Postgres restarting (a deploy, a reboot) kills every pooled connection, and
without a check each dead one failed the next request handed it until the pool replaced
it. With it, SQLAlchemy tries a connection before handing it out and swaps a dead one for
a new one, at the cost of a round trip per checkout (tests/test_engines.py).
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def make_engine(url: str, **options: Any) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True, **options)
