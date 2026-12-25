"""What the message after a bare amount is taken for (D112): small talk and questions are
answered as themselves and the amount keeps waiting, a cancel word is read as WhatsApp
reads it, and a name's day and the amount's currency mark carry over to the draft."""

import uuid

import httpx
import pytest
from sqlalchemy import func, select, update

from ava.content.tables import entry_drafts, users
from ava.entries.draft_changes import AWAITING_NAME
from ava.parsing.amount import Currency

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.category_client import FakeCategoriser, services_for
from ...support.entry_json import EntryDraftJson

NOT_A_NAME = (
    "halo",
    "makasih",
    "ok",
    "berapa pengeluaran bulan ini",
    "total belanja minggu ini",
    "berapa pengeluaranku?",
    "bantuan",
)
FULL_WIDTH_BATAL = "\uff22\uff21\uff34\uff21\uff2c"  # "BATAL" as a Japanese keyboard types it


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _waits(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        waiting = entry_drafts.c.transaction_name == AWAITING_NAME
        count = select(func.count()).select_from(entry_drafts).where(waiting)
        return await connection.scalar(count) or 0


async def _home_is_yen(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(home_currency=Currency.JPY)
        )


@pytest.mark.parametrize("message", NOT_A_NAME)
async def test_small_talk_or_a_question_is_answered_as_itself_and_pays_no_model(
    databases: Databases, message: str
) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser()
    async with ava_client(databases.app, services_for(model)) as client:
        await _draft(client, user_id, "25rb")
        answer = await _draft(client, user_id, message)
    assert answer["status"] == "not_an_entry"  # the front end asks it as a question
    assert model.asked == []


@pytest.mark.parametrize("message", NOT_A_NAME)
async def test_the_amount_still_waits_for_its_name_after_small_talk_or_a_question(
    databases: Databases, message: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        await _draft(client, user_id, message)
        named = await _draft(client, user_id, "kopi")
    assert (named["transaction_name"], named["amount_minor"]) == ("kopi", 25000)


@pytest.mark.parametrize("cancel", ["Batal!", "batal.", FULL_WIDTH_BATAL, "cancel"])
async def test_a_cancel_word_with_a_mark_or_in_full_width_ends_the_wait(
    databases: Databases, cancel: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        cancelled = await _draft(client, user_id, cancel)
    assert cancelled["status"] == "name_cancelled"
    assert await _waits(databases) == 0


async def test_a_day_in_the_name_dates_the_amount_as_one_message_would(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        named = await _draft(client, user_id, "kopi kemarin")
        whole = await _draft(client, user_id, "kopi 25rb kemarin")
    assert (named["transaction_name"], named["occurred_on"]) == ("kopi", whole["occurred_on"])


async def test_rupiah_with_no_mark_is_confirmed_by_a_yen_home_person_once_named(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _home_is_yen(databases, user_id)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "50rb")
        named = await _draft(client, user_id, "kopi")
    assert named.get("confirm_currency") is True


async def test_rupiah_typed_with_its_mark_is_not_asked_to_be_confirmed_once_named(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _home_is_yen(databases, user_id)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "Rp 50rb")
        named = await _draft(client, user_id, "kopi")
    assert (named["currency"], named.get("confirm_currency")) == ("IDR", False)
