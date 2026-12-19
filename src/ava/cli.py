"""The `ava` command: run the service, rebuild the help index, purge due deletions.

ava serve                 # the API on 127.0.0.1:8000
ava index-help            # re-embed the help pages (calls the embedding model)
ava purge-deletions       # delete owners past their 3-day grace, 2 a day (owner login)
ava purge                 # drop old drafts, idempotency keys and expired links (owner login)
ava deletions-reapply     # after a restore: show who on the deletion list came back; --yes deletes
ava fetch-prices          # currencies, gold and silver in rupiah and yen (cron, every 6 hours)
ava approvals list        # newcomers waiting for Arthur (D23)
ava approvals approve ID  # let one in; `decline ID` turns one away
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

import typer
import uvicorn
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api import create_app
from ava.approvals import decide, list_pending
from ava.engines import make_engine
from ava.help_index import OpenAICompatibleEmbedder, rebuild_help_index
from ava.mcp_server import build_mcp_server
from ava.owner_jobs import TAG_LENGTH, run_deletions, run_purge, run_reapply
from ava.price_fetch import run_fetch_prices
from ava.settings import AvaSettings
from ava.telemetry import configure_tracing

SERVICE_NAME = "ava"  # the name the pipeline's watcher looks for (AVA_WATCHED_SERVICES)

app = typer.Typer(no_args_is_help=True, help="Ava, the document and question agent.")
approvals_app = typer.Typer(no_args_is_help=True, help="Newcomers waiting for approval (D23).")
app.add_typer(approvals_app, name="approvals")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run Ava's API. Loopback by default; in a container, compose passes --host 0.0.0.0."""
    provider = configure_tracing(SERVICE_NAME)
    try:
        uvicorn.run(create_app(AvaSettings()), host=host, port=port)
    finally:
        if provider is not None:
            provider.shutdown()  # sends the spans still waiting in the batch


@app.command(name="index-help")
def index_help() -> None:
    settings = AvaSettings()
    embedder = OpenAICompatibleEmbedder(
        settings.embedding_url(), settings.model_api_key, settings.embedding_model
    )
    stored = asyncio.run(_index(settings, embedder))
    typer.echo(f"stored {stored} help chunks")


async def _index(settings: AvaSettings, embedder: OpenAICompatibleEmbedder) -> int:
    engine = make_engine(settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL"))
    try:
        return await rebuild_help_index(
            engine, embedder, settings.embedding_model, settings.monthly_budget_usd
        )
    finally:
        await engine.dispose()


@app.command(name="purge-deletions")
def purge_deletions() -> None:
    """Deletes owners past their grace period, at most 2 a day, alerting on each (owner login)."""
    run = asyncio.run(run_deletions(AvaSettings()))
    typer.echo(f"deleted {len(run.deleted)} owners; {run.still_due} wait for the next day")
    typer.echo(f"deleted the holdings of {run.holdings_deleted} people (D57)")


@app.command()
def purge() -> None:
    """Drops what was needed only for a while (owner login)."""
    result = asyncio.run(run_purge(AvaSettings()))
    typer.echo(
        f"purged {result.drafts} drafts, {result.idempotency_keys} idempotency keys, "
        f"{result.signin_links} sign-in links, {result.invites} invites, "
        f"{result.cached_answers} cached answers, {result.chat_messages} Ask messages, "
        f"closed {result.stale_requests} abandoned requests"
    )


@app.command(name="deletions-reapply")
def deletions_reapply(
    yes: bool = typer.Option(False, "--yes", help="Delete them; without it, only show who."),
) -> None:
    """After restoring a backup: deletes again every owner on the deletion list (owner login)."""
    plan, deleted = asyncio.run(run_reapply(AvaSettings(), is_confirmed=yes))
    typer.echo(f"{plan.listed} owners on the list; {len(plan.restored)} came back")
    typer.echo(f"{len(plan.restored_holdings)} people's deleted holdings came back")
    typer.echo(f"{len(plan.restored_choices)} switches people turned off came back on")
    for owner in plan.unexpected:
        tag = owner.owner_id.hex[:TAG_LENGTH]
        typer.echo(f"  check {owner.kind} {tag}: alive, with no deletion pending")
    if plan.is_anything_back and not yes:
        typer.echo("nothing deleted: check the list, then run again with --yes", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"{deleted} deleted again")


@app.command(name="fetch-prices")
def fetch_prices() -> None:
    """Fetches currency, gold and silver prices (D53); the server's cron runs it every 6 hours.
    Exits 1 when a half failed from both sources (the admin is alerted once)."""
    run = asyncio.run(run_fetch_prices(AvaSettings()))
    failed = ", ".join(run.failed) or "none"
    typer.echo(f"stored {run.stored} prices; failed from both sources: {failed}")
    if run.failed:
        raise typer.Exit(code=1)


@app.command()
def mcp(host: str = "127.0.0.1", port: int = 8001) -> None:
    """Serve Ava's tools over MCP. Put mcp-gateway in front; it forwards `_meta` unchanged."""
    settings = AvaSettings()
    engine = make_engine(settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL"))
    embedder = OpenAICompatibleEmbedder(
        settings.embedding_url(), settings.model_api_key, settings.embedding_model
    )
    server = build_mcp_server(engine, embedder, settings.token_secret())
    uvicorn.run(server.streamable_http_app(), host=host, port=port)


async def _with_connection[T](
    settings: AvaSettings, work: Callable[[AsyncConnection], Awaitable[T]]
) -> T:
    engine = make_engine(settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL"))
    try:
        async with engine.begin() as connection:
            return await work(connection)
    finally:
        await engine.dispose()


@approvals_app.command(name="list")
def approvals_list() -> None:
    pending = asyncio.run(_with_connection(AvaSettings(), list_pending))
    if not pending:
        typer.echo("nobody is waiting")
    for person in pending:
        handle = f" @{person.username}" if person.username else ""
        since = f"{person.requested_at:%Y-%m-%d %H:%M}"
        typer.echo(f"{person.user_id}  {person.display_name}{handle}  since {since}")


@approvals_app.command(name="approve")
def approvals_approve(user_id: uuid.UUID) -> None:
    _decide(user_id, approve=True)


@approvals_app.command(name="decline")
def approvals_decline(user_id: uuid.UUID) -> None:
    _decide(user_id, approve=False)


def _decide(user_id: uuid.UUID, approve: bool) -> None:
    changed = asyncio.run(
        _with_connection(AvaSettings(), lambda connection: decide(connection, user_id, approve))
    )
    if not changed:
        typer.echo(f"{user_id} is not waiting for approval", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"{user_id} {'approved' if approve else 'declined'}")
