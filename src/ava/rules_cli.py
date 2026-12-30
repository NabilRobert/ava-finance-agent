"""`ava rules`: the code rules (D157), each one's switch and its counts when it last changed.

ava rules                 # every rule: on or off, who changed it, and the counts then
ava rules off RULE        # switch a code answer off by hand; it stays off without the watch
ava rules on RULE         # switch it back on; its count starts again from now

A guard rail (secrets, other_account, advice, off_topic) is never switched off: `off`
refuses it. Ava's login is enough, as the switches hold no text and no person.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import typer
from sqlalchemy import select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.rule_switches import guard_rail_text, switch_by_hand
from ava.database.engines import make_engine
from ava.metadata.code_rules import GUARD_RAILS, CodeRule
from ava.metadata.tables import code_rule_switches
from ava.settings import AvaSettings

rules_app = typer.Typer(help="Code rules: which kinds of code answer are on (D157).")


async def _with_connection[T](work: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    settings = AvaSettings()
    engine = make_engine(settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL"))
    try:
        async with engine.begin() as connection:
            return await work(connection)
    finally:
        await engine.dispose()


async def _switch_rows(connection: AsyncConnection) -> dict[CodeRule, Row[tuple[object, ...]]]:
    rows = (await connection.execute(select(code_rule_switches))).all()
    return {CodeRule(row.rule): row for row in rows}


def rule_line(rule: CodeRule, row: Row[tuple[object, ...]] | None) -> str:
    """One rule's line: its state, and the counts of its last change."""
    kind = "guard rail" if rule in GUARD_RAILS else "code answer"
    if row is None:
        return f"{rule}: on ({kind}, never changed)"
    state = "off" if row.is_off else "on"
    return (
        f"{rule}: {state} ({kind}; {row.changed_by} on {row.changed_at:%Y-%m-%d %H:%M} UTC: "
        f"{row.failed_checks} failed checks, {row.thumbs_down} 👎 from {row.people} people "
        f"in {row.answers} answers)"
    )


@rules_app.callback(invoke_without_command=True)
def rules_list(context: typer.Context) -> None:
    """Every rule, on or off."""
    if context.invoked_subcommand is not None:
        return
    rows = asyncio.run(_with_connection(_switch_rows))
    for rule in CodeRule:
        typer.echo(rule_line(rule, rows.get(rule)))


def _switch(rule: CodeRule, is_off: bool) -> None:
    if is_off and rule in GUARD_RAILS:  # refused before the database; switch_by_hand also does
        typer.echo(guard_rail_text(rule), err=True)
        raise typer.Exit(code=1)
    now = datetime.now(UTC)
    asyncio.run(_with_connection(lambda connection: switch_by_hand(connection, rule, is_off, now)))
    typer.echo(f"{rule} is {'off' if is_off else 'on'}")


@rules_app.command(name="off")
def rules_off(rule: CodeRule) -> None:
    """Switch a code answer off: its questions go to the model. Refuses a guard rail."""
    _switch(rule, is_off=True)


@rules_app.command(name="on")
def rules_on(rule: CodeRule) -> None:
    """Switch a rule back on; only answers from now are counted."""
    _switch(rule, is_off=False)
