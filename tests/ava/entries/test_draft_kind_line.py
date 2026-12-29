"""The kind line at the draft route, the one every chat calls first (D156): a draft or note
carries the line for the web to show above it, and a message with nothing to offer goes on to
Ask, which gives the line, instead of "write it again with the amount". Every message is made
up."""

import uuid

import httpx

from ava.ask.kind_line import kind_text

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> dict[str, object]:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def test_a_draft_beside_a_wish_to_die_carries_the_kind_line(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "pengen mati aja, makan 20rb")

    assert draft["status"] == "draft"
    assert draft["kind_line"] == kind_text("plain", "id")


async def test_an_ordinary_draft_carries_no_kind_line(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "makan 20rb")

    assert draft.get("kind_line") is None


async def test_an_unreadable_amount_beside_a_wish_to_die_goes_on_to_ask(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        unreadable = await _draft(client, user_id, "utang 1,5,0")
        kind = await _draft(client, user_id, "pengen mati aja, utang 1,5,0")

    assert unreadable["status"] == "unreadable"
    assert kind["status"] == "not_an_entry"


async def test_a_count_beside_the_kind_line_is_no_entry(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        count = await _draft(client, user_id, "utang di 5 tempat, aku stres")
        bare = await _draft(client, user_id, "utang 5")

    assert count["status"] == "not_an_entry"  # Ask gives the line, not "Rp5 or Rp5.000?"
    assert bare["status"] == "choose_amount"


async def test_an_unreadable_amount_with_its_unit_beside_the_kind_line_goes_on_to_ask(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "pengen mati aja, utang 0rb")

    assert draft["status"] == "not_an_entry"
