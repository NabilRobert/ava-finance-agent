"""The help index: cut by heading, searched within one context only."""

import pytest
from sqlalchemy import select

from ava.ask.help_index import HELP_DIR, chunk_by_heading, rebuild_help_index, search_help
from ava.content.tables import model_spend
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.scripted_model import FakeEmbedder


def test_each_section_becomes_one_chunk_with_its_heading_path() -> None:
    chunks = chunk_by_heading("# Guide\n\n## First\nOne.\n\n## Second\nTwo.\n", "personal")
    assert [chunk.heading_path for chunk in chunks] == ["Guide > First", "Guide > Second"]
    assert chunks[1].body == "Guide > Second\nTwo."


def test_every_help_page_has_sections() -> None:
    for context in ("personal", "business"):
        assert chunk_by_heading((HELP_DIR / f"{context}.md").read_text(encoding="utf-8"), context)


async def test_a_search_returns_only_its_own_context(databases: Databases) -> None:
    embedder = FakeEmbedder()
    stored = await rebuild_help_index(databases.app, embedder, "bge-m3", cap_usd=3)
    [vector] = await embedder.embed(["deleting my data"])
    async with databases.app.connect() as connection:
        found = await search_help(connection, vector, "business")
    assert stored == 12
    assert found
    assert {chunk.context for chunk in found} == {"business"}


async def test_rebuilding_with_a_paid_model_records_its_spend(databases: Databases) -> None:
    await rebuild_help_index(databases.app, FakeEmbedder(), "text-embedding-3-small", cap_usd=3)
    async with databases.app.connect() as connection:
        assert (await connection.scalar(select(model_spend.c.spent_microusd)) or 0) > 0


async def test_rebuilding_is_refused_once_the_cap_is_reached(databases: Databases) -> None:
    with pytest.raises(RefusedError):
        await rebuild_help_index(databases.app, FakeEmbedder(), "text-embedding-3-small", cap_usd=0)
