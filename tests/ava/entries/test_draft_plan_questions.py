"""A plan question holding a length is no entry (D147): "extend my plan 3 months" was a draft
of 3. The draft endpoint is the one every chat calls first, so each chat asks it instead,
and its plan reader answers. So is a wrong-amount question, though it holds an amount. A
plan word with a price is still an entry, and so is a look-alike ("kelebihan bayar parkir")."""

import uuid

import httpx
import pytest

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import EntryDraftJson

PLAN_QUESTIONS_WITH_A_LENGTH = (
    "extend my plan 3 months",
    "perpanjang paket 3 bulan",
    "harga paket 6 bulan",
    "6ヶ月プランを延長",
    "salah transfer kelebihan 20rb gmn",
    "transfer kurang 10rb gimana",  # bug 202: asked about, so no draft
    "I paid 5k less, what now",
    "aku transfer 40rb kok belum aktif",
    "transfer 40rb udah diterima?",
)
ENTRIES_WITH_A_PLAN_WORD = (
    "langganan pribadi 40rb",
    "bayar paket 120000",
    "perpanjang stnk 250rb",
    "kelebihan bayar parkir 5rb",
    "transfer ke istri 200rb",
    "transfer kurang 10rb",  # asks nothing: the person confirms the draft
    "beli pulsa kurang 5rb",
    "udah bayar 50rb",
    "transfer 40rb udah masuk",
    "nomor hp baru 25rb",
    "pulsa admin 2rb",
)


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


@pytest.mark.parametrize("question", PLAN_QUESTIONS_WITH_A_LENGTH)
async def test_a_plan_question_with_a_length_is_no_entry(
    databases: Databases, question: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, question)
    assert draft["status"] == "not_an_entry"


@pytest.mark.parametrize("text", ENTRIES_WITH_A_PLAN_WORD)
async def test_a_plan_word_with_a_price_stays_an_entry(databases: Databases, text: str) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, text)
    assert draft["status"] != "not_an_entry"
