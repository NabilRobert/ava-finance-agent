"""A message drafted with spending or income picked on the web: the pick wins over what the
words suggest, and the category is chosen for it; without a pick the words decide."""

import uuid
from typing import Any

import httpx

from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, direction: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"user_id": str(user_id), "text": text}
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
