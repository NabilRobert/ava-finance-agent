"""The `ava` command: run the service, rebuild the help index, purge due deletions.

ava serve                 # the API on 127.0.0.1:8000
ava purge-deletions       # delete owners past their 3-day grace, 2 a day (owner login)
ava purge                 # drop old drafts, idempotency keys and expired links (owner login)
ava deletions-reapply     # after a restore: who on the deletion list came back; --yes deletes them
ava fetch-prices          # currencies, gold and silver in rupiah and yen (cron, every 6 hours)
ava people block ID       # Block someone for abuse: the account shuts and its sessions end
ava rules [on|off RULE]   # the code rules: list them, or switch one (D157; ava/rules_cli.py)
"""

import asyncio
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx
import typer
import uvicorn
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.api.app import create_app
from ava.ask.mcp_server import build_mcp_server
from ava.database.engines import make_engine
from ava.deletion.one_run import DeletionsRunningError
from ava.deletion.owner_jobs import TAG_LENGTH, run_deletions, run_purge, run_reapply
from ava.deletion.owners import GRACE_PERIOD
from ava.holdings.price_fetch import run_fetch_prices
from ava.people.approvals import block_person
from ava.rules_cli import rules_app
from ava.settings import AvaSettings
from ava.telemetry import configure_tracing
from ava.whatsapp.rekey import RekeyOutcome, rekey_numbers, waha_lid_lookup

SERVICE_NAME = "ava"  # the name the pipeline's watcher looks for (AVA_WATCHED_SERVICES)
# After a restore, whoever is back or not: the backup knows no payment and no Undo made since
# (bugs 293 and 295).
WAIT_STARTED_OVER = (
    "everyone's wait before a deletion for not paying started over:"
    " a new warning first, and at least 7 more days"
)
RUN_WITH_YES = "after a restore, run it with --yes too: it gives every coming deletion more time"

app = typer.Typer(no_args_is_help=True, help="Ava, the document and question agent.")
people_app = typer.Typer(no_args_is_help=True, help="People: personal use is open (2.2).")
app.add_typer(people_app, name="people")
app.add_typer(rules_app, name="rules")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run Ava's API. Loopback by default; in a container, compose passes --host 0.0.0.0."""
    provider = configure_tracing(SERVICE_NAME)
    try:
        uvicorn.run(create_app(AvaSettings()), host=host, port=port)
    finally:
        if provider is not None:
            provider.shutdown()  # sends the spans still waiting in the batch


@app.command(name="purge-deletions")
def purge_deletions() -> None:
    """Deletes owners past their grace period, at most 2 a day, alerting on each (owner login)."""
    try:
        run = asyncio.run(run_deletions(AvaSettings()))
    except DeletionsRunningError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from None  # so cron's heartbeat shows a run that hangs
    typer.echo(f"deleted {len(run.deleted)} owners; {run.still_due} wait for the next day")
    typer.echo(f"deleted the holdings of {run.holdings_deleted} people (D57)")
    typer.echo(f"deleted {run.unpaid_deleted} unpaid accounts; {run.unpaid_waiting} more are due")


@app.command()
def purge() -> None:
    """Drops what was needed only for a while (owner login)."""
    run = asyncio.run(run_purge(AvaSettings()))
    result = run.rows
    typer.echo(
        f"purged {result.drafts} entry drafts, {result.holding_drafts} asset drafts, "
        f"{result.idempotency_keys} idempotency keys, "
        f"{result.signin_links} sign-in links, {result.invites} invites, "
        f"{result.cached_answers} cached answers, {result.chat_messages} Ask messages, "
        f"closed {result.stale_requests} abandoned requests"
    )
    sign_ups = result.sign_ups
    typer.echo(
        f"purged {sign_ups.email_codes} email codes, {sign_ups.connect_links} connect links, "
        f"{sign_ups.unconnected_accounts} email accounts never connected to Telegram, "
        f"{sign_ups.report_tokens} code report tokens"
    )
    typer.echo(f"purged {result.closed_reports} reports done more than 90 days ago")
    typer.echo(f"removed {run.proof_files} payment proof files")
    typer.echo(f"purged {run.bell_notices} old bell notices")
    typer.echo(f"purged {run.payment_records} payment records older than ten years")
    typer.echo(f"purged {run.announcement_deliveries} announcement deliveries over a year old")


@app.command(name="deletions-reapply")
def deletions_reapply(
    yes: bool = typer.Option(False, "--yes", help="Do it; without it, only show who came back."),
) -> None:
    """After restoring a backup: deletes again every owner on the deletion list, and gives every
    other deletion more time (owner login)."""
    run = asyncio.run(run_reapply(AvaSettings(), is_confirmed=yes))
    plan = run.plan
    typer.echo(f"{plan.listed} owners on the list; {len(plan.restored)} came back")
    typer.echo(f"{len(plan.restored_holdings)} people's deleted holdings came back")
    typer.echo(f"{len(plan.restored_choices)} switches people turned off came back on")
    for owner in plan.unexpected:
        tag = owner.owner_id.hex[:TAG_LENGTH]
        typer.echo(f"  check {owner.kind} {tag}: alive, with no deletion pending")
    if plan.is_anything_back and not yes:
        typer.echo("nothing deleted: check the list, then run again with --yes", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"{run.deleted} deleted again")
    if not yes:
        typer.echo(RUN_WITH_YES)
        return
    typer.echo(f"{run.postponed} waiting deletions moved to {GRACE_PERIOD.days} days from now")
    typer.echo(WAIT_STARTED_OVER)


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
    server = build_mcp_server(engine, settings.token_secret())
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


@people_app.command(name="block")
def people_block(user_id: uuid.UUID) -> None:
    """Shuts the account, ends its web sessions, forgets its name (D36) and deletes its data
    a week later unless the admin unblocks it (D91)."""
    now = datetime.now(UTC)
    deadline = asyncio.run(
        _with_connection(AvaSettings(), lambda connection: block_person(connection, user_id, now))
    )
    if deadline is None:
        typer.echo(f"{user_id} is not a person Yosan knows, or is already blocked", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"{user_id} blocked; their data is deleted after {deadline:%Y-%m-%d %H:%M} UTC")


WAHA_TIMEOUT_SECONDS = 10.0  # one lookup per number-keyed row; a hung WAHA fails the row


@app.command(name="whatsapp-rekey-numbers")
def whatsapp_rekey_numbers(
    yes: bool = typer.Option(False, "--yes", help="Move the rows; without it, only count."),
    waha_url: str = typer.Option("http://waha:3000", envvar="WAHA_URL"),
    waha_api_key: str = typer.Option(..., envvar="WAHA_API_KEY", show_default=False),
    waha_session: str = typer.Option("default", envvar="WAHA_SESSION"),
) -> None:
    """What the WhatsApp service's startup re-key would do with the WhatsApps still keyed by
    number, for every such row; with --yes, does it (without telling the admin about
    flagged rows, which the service does). Prints counts only (docs/deploy.md)."""

    async def rekey(connection: AsyncConnection) -> Counter[RekeyOutcome]:
        async with httpx.AsyncClient(timeout=WAHA_TIMEOUT_SECONDS) as client:
            lookup = waha_lid_lookup(client, waha_url, waha_api_key, waha_session)
            return (await rekey_numbers(connection, lookup, is_confirmed=yes)).outcomes

    try:
        outcomes = asyncio.run(_with_connection(AvaSettings(), rekey))
    except SQLAlchemyError as error:
        # Its text can carry a LID or a phone number, which this command never prints.
        typer.echo(
            f"the database refused the run ({type(error).__name__}); nothing moved", err=True
        )
        raise typer.Exit(code=1) from None
    for outcome in RekeyOutcome:
        typer.echo(f"{outcome.value}: {outcomes[outcome]}")
    if not yes:
        typer.echo("dry run: nothing moved; run again with --yes to move the rekeyed rows")
