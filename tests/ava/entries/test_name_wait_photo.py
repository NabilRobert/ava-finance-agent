"""A bare amount sent with a photo (D112): Ava keeps only a marker that the photo waits in
the front end's memory, and the named draft says so, so a front end that restarted since
can tell the photo was lost."""

import uuid

import httpx

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import EntryDraftJson


async def _draft(
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    text: str,
    *,
    has_photo: bool = False,
    key: str | None = None,
) -> EntryDraftJson:
    """`key`: the idempotency key, to send a repeat; None: a new one each time."""
    body: dict[str, str | bool] = {"user_id": str(user_id), "text": text, "has_photo": has_photo}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers(key))).json()


async def test_a_named_wait_says_its_photo_was_waiting(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", has_photo=True)
        named = await _draft(client, user_id, "kopi")
    assert named.get("photo_was_waiting") is True


async def test_a_named_text_only_wait_says_no_photo_was_waiting(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        named = await _draft(client, user_id, "kopi")
    assert named["status"] == "draft"
    assert "photo_was_waiting" not in named


async def test_a_repeat_of_the_bare_amount_after_its_name_still_says_the_photo_waited(
    databases: Databases,
) -> None:
    user_id, key = await add_person(databases.app), str(uuid.uuid4())
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", has_photo=True, key=key)
        await _draft(client, user_id, "kopi")
        repeat = await _draft(client, user_id, "25rb", has_photo=True, key=key)
    assert (repeat["transaction_name"], repeat.get("photo_was_waiting")) == ("kopi", True)


async def test_a_photo_with_a_whole_entry_is_not_said_to_have_waited(
    databases: Databases,
) -> None:
    """Only a bare amount's wait keeps the marker: a whole entry's photo never waited."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 25rb", has_photo=True)
    assert draft["status"] == "draft"
    assert "photo_was_waiting" not in draft
