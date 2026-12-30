"""At the draft route, the one every chat calls first (D156, fix 6): a question holding a
number goes on to Ask, an entry beside the same words is drafted. Every message is made up."""

import uuid

import httpx
import pytest

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers

OFFERED = ("draft", "choose_amount")  # an entry, drafted or with its amounts to pick from


async def _status(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> object:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()["status"]


@pytest.mark.parametrize(
    "message",
    ["punya 20jt enaknya diapain", "bikinin 3 pantun lucu", "gimana biar hemat 500rb"],
)
async def test_a_question_with_a_number_goes_on_to_ask(databases: Databases, message: str) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        status = await _status(client, user_id, message)

    assert status == "not_an_entry"


@pytest.mark.parametrize("message", ["beli saham ANTM 20jt", "bikin kue 3 loyang 150rb"])
async def test_an_entry_with_the_same_words_is_offered(databases: Databases, message: str) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        status = await _status(client, user_id, message)

    assert status in OFFERED  # "bikin kue 3 loyang 150rb" asks which of its amounts
