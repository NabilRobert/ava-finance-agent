"""The `ava` command: run the service, rebuild the help index, purge due deletions.

ava serve                 # the API on 127.0.0.1:8000
ava index-help            # re-embed the help pages (calls the embedding model)
ava purge-deletions       # delete owners whose 3-day grace period is over
"""

import asyncio
from datetime import UTC, datetime

import typer
import uvicorn
from sqlalchemy.ext.asyncio import create_async_engine

from ava.api import create_app
from ava.deletion import purge_due_deletions
from ava.file_store import FileStore
from ava.help_index import OpenAICompatibleEmbedder, rebuild_help_index
from ava.mcp_server import build_mcp_server
from ava.settings import AvaSettings

app = typer.Typer(no_args_is_help=True, help="Ava, the document and question agent.")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run Ava's API. Loopback by default: Project 9 reaches it on the same machine."""
    uvicorn.run(create_app(AvaSettings()), host=host, port=port)


@app.command(name="index-help")
def index_help() -> None:
    settings = AvaSettings()
    embedder = OpenAICompatibleEmbedder(
        settings.model_base_url, settings.model_api_key, settings.embedding_model
    )
    stored = asyncio.run(_index(settings, embedder))
    typer.echo(f"stored {stored} help chunks")


async def _index(settings: AvaSettings, embedder: OpenAICompatibleEmbedder) -> int:
    engine = create_async_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )
    try:
        return await rebuild_help_index(
            engine, embedder, settings.embedding_model, settings.spend_cap_usd
        )
    finally:
        await engine.dispose()


@app.command(name="purge-deletions")
def purge_deletions() -> None:
    purged = asyncio.run(_purge(AvaSettings()))
    typer.echo(f"deleted {purged} owners whose grace period was over")


async def _purge(settings: AvaSettings) -> int:
    engine = create_async_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )
    try:
        return await purge_due_deletions(engine, datetime.now(UTC), FileStore(settings.files_dir))
    finally:
        await engine.dispose()


@app.command()
def mcp(host: str = "127.0.0.1", port: int = 8001) -> None:
    """Serve Ava's tools over MCP. Put mcp-gateway in front; it forwards `_meta` unchanged."""
    settings = AvaSettings()
    engine = create_async_engine(
        settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    )
    embedder = OpenAICompatibleEmbedder(
        settings.model_base_url, settings.model_api_key, settings.embedding_model
    )
    server = build_mcp_server(engine, embedder, settings.token_secret())
    uvicorn.run(server.streamable_http_app(), host=host, port=port)
