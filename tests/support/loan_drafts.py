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


async def saved_payment(client: httpx.AsyncClient, user_id: uuid.UUID, **on_draft: object) -> str:
    """The id of a saved "cicilan motor" of Rp1.200.000, with these choices made on its draft."""
    draft = await draft_from(client, user_id, "cicilan motor 1,2jt")
    if on_draft:
        await change_draft(client, user_id, draft["draft_id"], **on_draft)
    saved = await confirm(client, user_id, draft["draft_id"], occurred_on=PAID_ON.isoformat())
    return saved["entry_id"]


async def change_saved(
    client: httpx.AsyncClient, user_id: uuid.UUID, entry_id: str, **fields: object
) -> None:
    body = {"user_id": str(user_id), **fields}
    answer = await client.patch(f"/v1/entries/{entry_id}", json=body, headers=headers())
    assert answer.status_code == 200


async def owed(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.app.connect() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        worth = await worth_for(connection, user_id, "IDR", date.max)
    assert worth is not None
    return worth.owed
