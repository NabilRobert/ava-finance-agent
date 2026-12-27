"""People and holdings for the WhatsApp asset tests (D119): someone connected with assets
switched on, and what their messages became in the database."""

import uuid
from datetime import date
from typing import Final, NamedTuple

from sqlalchemy import func, select

from ava.content.asset_tables import holding_amounts, holding_drafts, holdings
from ava.content.tables import entry_drafts
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from bot.language import Language

from ..conftest import Databases
from .ava_client import headers
from .holding_api import SWITCH_ON
from .holding_fixtures import add_gold
from .whatsapp_fixtures import new_lid
from .whatsapp_people import connect_directly, ready_person
from .whatsapp_talk import Talk

TWO_GOLD_AMOUNTS: Final = (1_000, 2_000)  # milligrams: 1 g and 2 g, both named "emas"

WHATSAPP_PERSON_TELEGRAM_ID: Final = 5353  # not the bot tests' person, who is there too

# What a holding draft holds: its side, kind (None: still asked), name, unit and amount.
type DraftedHolding = tuple[str, str | None, str, str, int | None]


class DraftedEntry(NamedTuple):
    """What an entry's draft holds, as first read."""

    name: str
    amount_minor: int | None  # None: still to be picked
    day: date


async def someone_with_assets(
    databases: Databases, chat: Talk, language: Language = "en", is_on: bool = True
) -> tuple[uuid.UUID, str]:
    """A connected person and their chat's LID, with assets switched on unless told not to."""
    user_id = await ready_person(databases.app, WHATSAPP_PERSON_TELEGRAM_ID, language=language)
    lid = new_lid()
    await connect_directly(databases.app, user_id, lid)
    if is_on:
        await switch_assets_on(chat, user_id)
    return user_id, lid


async def switch_assets_on(chat: Talk, user_id: uuid.UUID) -> None:
    switched = await chat.ava.post(
        f"/v1/people/{user_id}/assets", json=SWITCH_ON, headers=headers()
    )
    assert switched.status_code == 200, switched.text


async def add_two_golds(databases: Databases, user_id: uuid.UUID) -> None:
    """Two holdings named "emas", so a new amount has to ask which one."""
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        for milligrams in TWO_GOLD_AMOUNTS:
            await add_gold(connection, user_id, milligrams)


async def drafted_holdings(databases: Databases, user_id: uuid.UUID) -> list[DraftedHolding]:
    """The person's holding drafts as first read, oldest first."""
    columns = holding_drafts.c
    query = (
        select(columns.side, columns.kind, columns.name, columns.unit, columns.amount_minor)
        .where(columns.user_id == user_id)
        .order_by(columns.created_at)
    )
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(query)).all()
    return [(row.side, row.kind, row.name, row.unit, row.amount_minor) for row in rows]


async def drafted_entries(databases: Databases, user_id: uuid.UUID) -> list[DraftedEntry]:
    """The person's entry drafts, oldest first."""
    columns = entry_drafts.c
    query = (
        select(columns.transaction_name, columns.amount_minor, columns.occurred_on)
        .where(columns.user_id == user_id)
        .order_by(columns.created_at)
    )
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(query)).all()
    return [DraftedEntry(row.transaction_name, row.amount_minor, row.occurred_on) for row in rows]


async def saved_holdings(databases: Databases, user_id: uuid.UUID) -> list[tuple[str, str]]:
    """The name and kind of each saved holding, by name."""
    query = select(holdings.c.name, holdings.c.kind).where(holdings.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(query.order_by(holdings.c.name))).all()
    return [(row.name, row.kind) for row in rows]


async def amounts_kept(databases: Databases, user_id: uuid.UUID) -> list[int]:
    """Every amount kept for the person's holdings, smallest first."""
    query = select(holding_amounts.c.amount_minor).where(holding_amounts.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return sorted((await connection.scalars(query)).all())


async def entry_draft_count(databases: Databases, user_id: uuid.UUID) -> int:
    query = select(func.count()).where(entry_drafts.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) or 0
