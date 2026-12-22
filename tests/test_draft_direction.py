"""A message drafted with spending or income picked on the web: the pick wins over what the
words suggest, and the category is chosen for it; without a pick the words decide."""

import uuid

import httpx

from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.entry_json import EntryDraftJson


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, direction: str | None = None
) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    if direction is not None:
        body["direction"] = direction
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def test_a_picked_income_wins_over_spending_words(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 35rb", direction="income")
    assert draft["direction"] == "income"
    assert draft["category"] in draft["category_choices"] == ["Gaji", "Pemasukan Lain"]


async def test_a_picked_spending_wins_over_income_words(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "gaji 5jt masuk", direction="spending")
    assert draft["direction"] == "spending"


async def test_without_a_pick_the_words_decide(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "gaji 5jt masuk")
    assert draft["direction"] == "income"


async def _flip(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, direction: str
) -> dict[str, object]:
    body = {"user_id": str(user_id), "direction": direction}
    response = await client.patch(f"/v1/entries/drafts/{draft_id}", json=body, headers=headers())
    return response.json()


async def test_flipping_a_draft_to_income_files_it_on_the_income_side(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 35rb")
        flipped = await _flip(client, user_id, draft["draft_id"], "income")
        confirm_url = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        saved = (
            await client.post(confirm_url, json={"user_id": str(user_id)}, headers=headers())
        ).json()
    assert (flipped["direction"], flipped["category"]) == ("income", "Pemasukan Lain")
    assert flipped["category_choices"] == ["Gaji", "Pemasukan Lain"]
    assert (saved["direction"], saved["category"]) == ("income", "Pemasukan Lain")


async def test_flipping_back_finds_the_spending_category_again(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 35rb")
        await _flip(client, user_id, draft["draft_id"], "income")
        back = await _flip(client, user_id, draft["draft_id"], "spending")
    assert (back["direction"], back["category"]) == ("spending", "Makan")


async def test_a_flipped_draft_offers_the_person_s_own_categories_of_that_side(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    bonus = {"user_id": str(user_id), "name": "bonus", "direction": "income"}
    async with ava_client(databases.app) as client:
        await client.post("/v1/categories", json=bonus, headers=headers())
        draft = await _draft(client, user_id, "kopi 35rb")
        flipped = await _flip(client, user_id, draft["draft_id"], "income")
    assert flipped["category_choices"] == ["Gaji", "Bonus", "Pemasukan Lain"]
