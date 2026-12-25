"""A bare amount waits for its name (D112): "25rb" is asked what it was for, and the next
message names it, cancels it, or is read as itself."""

import asyncio
import uuid
from datetime import timedelta

import httpx
from sqlalchemy import func, select, update

from ava.content.tables import entry_drafts
from ava.entries.name_wait import NAME_WAIT

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.category_client import FakeCategoriser, services_for
from ...support.entry_json import EntryDraftJson


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, business_id: uuid.UUID | None = None
) -> EntryDraftJson:
    """`business_id`: the business's ledger the message is written to; None: the person's own."""
    body = {"user_id": str(user_id), "text": text}
    if business_id is not None:
        body["business_id"] = str(business_id)
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _drafts_kept(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(entry_drafts)) or 0


async def test_a_bare_amount_asks_for_its_name_and_pays_no_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model)) as client:
        asked = await _draft(client, user_id, "25rb")
    assert asked["status"] == "needs_name"
    assert model.asked == []


async def test_needs_name_carries_the_waiting_drafts_id(databases: Databases) -> None:
    """A front end keys what waits with the amount (a photo) by this id."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        asked = await _draft(client, user_id, "25rb")
        named = await _draft(client, user_id, "kopi")
    assert asked["draft_id"] == named["draft_id"]


async def test_the_next_message_names_it_and_files_it_by_that_name(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        draft = await _draft(client, user_id, "kopi")
    assert draft["status"] == "draft"
    named = (draft["transaction_name"], draft["amount_minor"], draft["category"])
    assert named == ("kopi", 25000, "Makan")


async def test_an_income_name_files_the_amount_as_income(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "10jt")
        draft = await _draft(client, user_id, "gaji")
    assert (draft["direction"], draft["category"]) == ("income", "Gaji")


async def test_a_name_in_japanese_names_it(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "35.000")
        draft = await _draft(client, user_id, "コーヒー")
    assert (draft["transaction_name"], draft["amount_minor"]) == ("コーヒー", 35000)


async def test_batal_ends_the_wait_and_drops_the_amount(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        cancelled = await _draft(client, user_id, "Batal")
        after = await _draft(client, user_id, "kopi")
    assert (cancelled["status"], after["status"]) == ("name_cancelled", "not_an_entry")
    assert await _drafts_kept(databases) == 0


async def test_a_full_entry_instead_of_a_name_is_a_new_entry(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        draft = await _draft(client, user_id, "kopi 35rb")
    assert (draft["transaction_name"], draft["amount_minor"]) == ("kopi", 35000)
    assert await _drafts_kept(databases) == 1  # the waiting amount went


async def test_a_question_instead_of_a_name_ends_the_wait(databases: Databases) -> None:
    """A question with no question word; one with ("berapa...?") keeps the wait open
    (test_name_wait_replies.py)."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        asked = await _draft(client, user_id, "bisa dihapus?")
    assert asked["status"] == "not_an_entry"
    assert await _drafts_kept(databases) == 0


async def test_a_name_after_the_wait_runs_out_is_read_as_itself(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        async with databases.owner.begin() as connection:
            older = entry_drafts.c.created_at - NAME_WAIT - timedelta(minutes=1)
            await connection.execute(update(entry_drafts).values(created_at=older))
        late = await _draft(client, user_id, "kopi")
    assert late["status"] == "not_an_entry"


async def test_a_waiting_amount_cannot_be_saved(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        async with databases.owner.connect() as connection:
            draft_id = await connection.scalar(select(entry_drafts.c.draft_id))
        body = {"user_id": str(user_id)}
        url = f"/v1/entries/drafts/{draft_id}/confirm"
        response = await client.post(url, json=body, headers=headers())
    assert response.status_code == 404


async def test_two_names_at_once_name_it_once(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        first, second = await asyncio.gather(
            _draft(client, user_id, "kopi"), _draft(client, user_id, "teh")
        )
    assert sorted([first["status"], second["status"]]) == ["draft", "not_an_entry"]
    assert await _drafts_kept(databases) == 1


async def test_another_persons_name_never_finishes_my_amount(databases: Databases) -> None:
    mine, theirs = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, mine, "25rb")
        their_reply = await _draft(client, theirs, "kopi")
        my_draft = await _draft(client, mine, "kopi")
    assert (their_reply["status"], my_draft["status"]) == ("not_an_entry", "draft")


async def test_amounts_to_choose_from_with_no_words_pay_no_model(databases: Databases) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model)) as client:
        draft = await _draft(client, user_id, "3 2")
    assert (draft["status"], draft["category"]) == ("choose_amount", "Lainnya")
    assert model.asked == []


async def test_an_amount_for_the_business_is_not_named_in_my_own_ledger(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", business_id)
        mine = await _draft(client, user_id, "kopi")
        the_business = await _draft(client, user_id, "kopi", business_id)
    assert (mine["status"], the_business["status"]) == ("not_an_entry", "draft")
