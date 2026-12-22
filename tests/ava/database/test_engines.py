"""An engine from make_engine survives Postgres killing its pooled connections, as a
restart does: the next query gets a fresh connection instead of failing."""

from sqlalchemy import text

from ava.database.engines import make_engine

from ...conftest import Databases, run_as_admin


async def test_a_query_after_the_pooled_connection_is_killed_still_succeeds(
    databases: Databases,
) -> None:
    engine = make_engine(databases.owner.url.render_as_string(hide_password=False))
    try:
        async with engine.connect() as connection:
            backend = await connection.scalar(text("SELECT pg_backend_pid()"))
        await run_as_admin(f"SELECT pg_terminate_backend({int(backend)})")

        async with engine.connect() as connection:
            answer = await connection.scalar(text("SELECT 1"))
    finally:
        await engine.dispose()
    assert answer == 1
