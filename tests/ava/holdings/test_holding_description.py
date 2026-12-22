"""A holding's description, "Keterangan" (slice A6a): given when adding, changed or cleared
in the drawer, set on a draft and saved on its ✅, refused like a name when it holds a card
number, and never sent to the model by Ask. The export's column is in
test_holdings_export.py."""

import json
import uuid
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import update

from ava.ask.holdings import holdings_for_model
from ava.content.asset_tables import holdings
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.request.fields import MAX_HOLDING_DESCRIPTION_CHARS

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_api import LAND, add_holding, holding_path, person_with_assets
from ...support.holding_fixtures import add_gold, add_price, switch_assets

HOUSE = "rumah di Bandung, dibeli dengan KPR"
CARD_NUMBER = "kartu 4111 1111 1111 1111"


async def _detail(
    client: httpx.AsyncClient, user_id: uuid.UUID, holding_id: str
) -> dict[str, object]:
    return (await client.get(holding_path(user_id, holding_id), headers=headers())).json()


async def _draft_saved(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, description: str
) -> str:
    """A holding drafted from `text`, given `description` on its card, then ✅."""
    body = {"user_id": str(user_id), "text": text}
    draft = (await client.post("/v1/holdings/drafts", json=body, headers=headers())).json()
    path = f"/v1/holdings/drafts/{draft['draft_id']}"
    changed = {"user_id": str(user_id), "description": description}
    await client.patch(path, json=changed, headers=headers())
    saved = await client.post(
        f"{path}/confirm", params={"user_id": str(user_id)}, headers=headers()
    )
    return saved.json()["holding_id"]


async def test_a_description_given_when_adding_shows_trimmed_in_the_detail(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_holding(client, user_id, LAND, description=f"  {HOUSE}  ")
    assert added.json()["description"] == HOUSE


async def test_changing_the_description_keeps_the_new_one(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        path = holding_path(user_id, holding_id)
        changed = await client.patch(path, json={"description": HOUSE}, headers=headers())
    assert changed.json()["description"] == HOUSE


async def test_a_null_description_clears_it(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_holding(client, user_id, LAND, description=HOUSE)
        path = holding_path(user_id, added.json()["holding_id"])
        cleared = await client.patch(path, json={"description": None}, headers=headers())
    assert cleared.json()["description"] is None


@pytest.mark.parametrize(
    "description", ["x" * (MAX_HOLDING_DESCRIPTION_CHARS + 1), "   ", "rumah\x00"]
)
async def test_a_description_too_long_empty_or_with_a_nul_is_refused(
    databases: Databases, description: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await add_holding(client, user_id, LAND, description=description)
    assert refused.status_code == 422


async def test_a_description_with_a_card_number_is_refused_in_the_drawer(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        path = holding_path(user_id, holding_id)
        refused = await client.patch(path, json={"description": CARD_NUMBER}, headers=headers())
    assert (refused.status_code, refused.json()["detail"]) == (422, "sensitive_number")


async def test_a_description_with_a_card_number_is_refused_on_a_draft(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        body = {"user_id": str(user_id), "text": "tanah 300jt"}
        draft = (await client.post("/v1/holdings/drafts", json=body, headers=headers())).json()
        changed = {"user_id": str(user_id), "description": CARD_NUMBER}
        path = f"/v1/holdings/drafts/{draft['draft_id']}"
        refused = await client.patch(path, json=changed, headers=headers())
    assert (refused.status_code, refused.json()["detail"]) == (422, "sensitive_number")


async def test_a_drafts_description_is_saved_with_a_new_holding_on_its_tick(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = await _draft_saved(client, user_id, "tanah 300jt", HOUSE)
        detail = await _detail(client, user_id, holding_id)
    assert detail["description"] == HOUSE


async def test_a_drafts_description_is_saved_on_an_update_of_a_holding(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        first = await _draft_saved(client, user_id, "tanah 300jt", "warisan")
        updated = await _draft_saved(client, user_id, "tanah 350jt", HOUSE)
        detail = await _detail(client, user_id, updated)
    assert updated == first
    assert detail["description"] == HOUSE


async def test_ask_never_sends_a_description_to_the_model(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    async with databases.app.begin() as connection:
        await scope_to(connection, owner)
        await switch_assets(connection, user_id, is_on=True)
        await add_gold(connection, user_id, 10_000)
        await connection.execute(update(holdings).values(description=HOUSE))
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))
        sent = await holdings_for_model(connection, owner, None)
    assert sent["status"] == "ok"
    assert len(sent["lines"]) == 1
    assert HOUSE not in json.dumps(sent)
