"""The help index: cut by heading, searched within one context only."""

from ava.help_index import HELP_DIR, chunk_by_heading, rebuild_help_index, search_help
from tests.conftest import Databases
from tests.scripted_model import FakeEmbedder


def test_each_section_becomes_one_chunk_with_its_heading_path() -> None:
    chunks = chunk_by_heading("# Guide\n\n## First\nOne.\n\n## Second\nTwo.\n", "personal")
    assert [chunk.heading_path for chunk in chunks] == ["Guide > First", "Guide > Second"]
    assert chunks[1].body == "Guide > Second\nTwo."


def test_every_help_page_has_sections() -> None:
    for context in ("personal", "business"):
        assert chunk_by_heading((HELP_DIR / f"{context}.md").read_text(encoding="utf-8"), context)


async def test_a_search_returns_only_its_own_context(databases: Databases) -> None:
    embedder = FakeEmbedder()
    stored = await rebuild_help_index(databases.app, embedder)
    [vector] = await embedder.embed(["deleting my data"])
    async with databases.app.connect() as connection:
        found = await search_help(connection, vector, "business")
    assert stored == 12
    assert found
    assert {chunk.context for chunk in found} == {"business"}
