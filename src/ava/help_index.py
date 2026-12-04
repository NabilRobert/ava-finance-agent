"""The help index: Ava's own help pages, cut by heading and searched by meaning (A5, D5).

Each context (personal, business) has its own page in src/ava/help/. A chunk
is one section, with its heading path in front, so it makes sense on its
own. Search is filtered by context first, then ranked by cosine distance.
"""

import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from openai import AsyncOpenAI
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import help_chunks

HELP_DIR = Path(__file__).parent / "help"
CONTEXTS = ("personal", "business")
SECTION_HEADING = re.compile(r"^## (?P<title>.+)$", re.MULTILINE)
RESULTS_PER_SEARCH = 3


@dataclass(frozen=True)
class HelpChunk:
    context: str
    heading_path: str
    body: str


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAICompatibleEmbedder:
    """Embeddings from any OpenAI-compatible endpoint: SumoPod, or Ollama locally (D15)."""

    def __init__(self, base_url: str, api_key: str | None, model: str) -> None:
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key or "not-needed")
        self._model = model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(model=self._model, input=texts)
        return [item.embedding for item in response.data]


def chunk_by_heading(markdown: str, context: str) -> list[HelpChunk]:
    """One chunk per `## ` section, prefixed with the page title and the section heading."""
    title = markdown.splitlines()[0].removeprefix("# ").strip()
    sections = SECTION_HEADING.split(markdown)[1:]  # [title, body, title, body, ...]
    chunks: list[HelpChunk] = []
    for heading, body in zip(sections[0::2], sections[1::2], strict=True):
        path = f"{title} > {heading.strip()}"
        chunks.append(HelpChunk(context, path, f"{path}\n{body.strip()}"))
    return chunks


async def rebuild_help_index(engine: AsyncEngine, embedder: Embedder) -> int:
    """Re-embeds every help page; returns how many chunks were stored."""
    chunks = [
        chunk
        for context in CONTEXTS
        for chunk in chunk_by_heading(
            (HELP_DIR / f"{context}.md").read_text(encoding="utf-8"), context
        )
    ]
    vectors = await embedder.embed([chunk.body for chunk in chunks])
    rows = [
        {
            "chunk_id": uuid.uuid4(),
            "context": c.context,
            "heading_path": c.heading_path,
            "body": c.body,
            "embedding": v,
        }
        for c, v in zip(chunks, vectors, strict=True)
    ]
    async with engine.begin() as connection:
        await connection.execute(delete(help_chunks))
        await connection.execute(insert(help_chunks), rows)
    return len(rows)


async def search_help(
    connection: AsyncConnection, query_vector: list[float], context: str
) -> list[HelpChunk]:
    result = await connection.execute(
        select(help_chunks.c.context, help_chunks.c.heading_path, help_chunks.c.body)
        .where(help_chunks.c.context == context)
        .order_by(help_chunks.c.embedding.cosine_distance(query_vector))
        .limit(RESULTS_PER_SEARCH)
    )
    return [HelpChunk(*row) for row in result.all()]
