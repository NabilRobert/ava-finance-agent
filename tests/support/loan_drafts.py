"""People with a loan, and drafts that pay it, for the loan payment tests (D162)."""

import uuid
from datetime import date

import httpx

from ava.database.owner_scope import scope_to
from ava.holdings.worth_store import worth_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ..conftest import Databases
from .ava_client import add_person, headers
from .entry_json import EntryDraftJson, SavedEntryJson
from .holding_fixtures import add_loan, switch_assets

TYPED_ON = date(2026, 12, 1)
PAID_ON = date(2027, 1, 1)


async def person_owing(databases: Databases, rupiah: int = 15_000_000) -> tuple[uuid.UUID, str]:
    """Someone with assets on and a loan "motor", and the loan's id."""
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)
        return user_id, str(await add_loan(connection, user_id, rupiah, TYPED_ON))


async def draft_from(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def change_draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **fields: object
) -> EntryDraftJson:
    body = {"user_id": str(user_id), **fields}
    path = f"/v1/entries/drafts/{draft_id}"
    return (await client.patch(path, json=body, headers=headers())).json()


async def confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **fixes: object
) -> SavedEntryJson:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    body = {"user_id": str(user_id), **fixes}
    return (await client.post(path, json=body, headers=headers())).json()


async def owed(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.app.connect() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        worth = await worth_for(connection, user_id, "IDR", date.max)
    assert worth is not None
    return worth.owed
