"""A plain money question (D125) holding a number is no entry: "3 pengeluaran terbesar bulan
ini" is the biggest-3 question, not Rp3 or Rp3.000 (bug hunt 158). The draft endpoint is
the one every chat calls first, so Telegram, WhatsApp and the web all ask it instead."""

import uuid
from datetime import UTC, date, datetime

import httpx
import pytest

from ava.ask.plain_reader import Asked, read_plain
from ava.content.category_tables import custom_categories
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.corpus import DEV_CORPUS, Outcome, load_corpus

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import EntryDraftJson

COUNT_QUESTIONS = (
    "3 pengeluaran terbesar bulan ini",
    "5 pengeluaran terbesar bulan ini",
    "3 biggest expenses this month",
    "top 5 spending this month",
    "3 makan terbesar bulan ini",
)
YEAR_QUESTIONS = (  # the year alone was read as an amount: a draft of Rp2.025
    "pengeluaran desember 2025",
    "3 pengeluaran terbesar desember 2025",
    "top 3 expenses in december 2025",
)
ENTRIES_WITH_A_COUNT = ("beli 3 kopi 25rb", "bayar kos bulan ini 1jt", "makan 3 bulan ini 50rb")


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


@pytest.mark.parametrize("question", COUNT_QUESTIONS + YEAR_QUESTIONS)
async def test_a_plain_question_with_a_number_is_no_entry(
    databases: Databases, question: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, question)
    assert draft["status"] == "not_an_entry"


async def test_a_count_question_on_an_own_category_is_no_entry(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            custom_categories.insert().values(
                category_id=uuid.uuid4(),
                owner_kind="user",
                owner_id=user_id,
                name="Jajan",
                direction=EntryDirection.SPENDING,
                colour="#000000",
                icon="tag",
                created_at=datetime.now(UTC),
            )
        )
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "3 jajan terbesar bulan ini")
    assert draft["status"] == "not_an_entry"


async def test_a_count_question_while_an_amount_waits_keeps_the_wait(
    databases: Databases,
) -> None:
    """Its words are no name, and its number no amount: "kopi" still names the 25rb."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        asked = await _draft(client, user_id, "3 pengeluaran terbesar bulan ini")
        named = await _draft(client, user_id, "kopi")
    assert asked["status"] == "not_an_entry"
    assert (named["transaction_name"], named["amount_minor"]) == ("kopi", 25000)


@pytest.mark.parametrize("text", ENTRIES_WITH_A_COUNT)
async def test_an_entry_with_a_count_beside_its_amount_is_still_drafted(
    databases: Databases, text: str
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, text)
    assert draft["status"] == "draft"


def test_no_entry_in_the_dev_corpus_reads_as_a_plain_question() -> None:
    """The guard for a new word in plain_words.py: it must not take an entry away. The
    held-out set is for measuring only, so it isn't used here."""
    asked = Asked(date(2026, 12, 28))
    entries = [
        message.text for message in load_corpus(DEV_CORPUS) if message.outcome is Outcome.ENTRY
    ]
    taken = [text for text in entries if read_plain(text, asked) is not None]
    assert entries
    assert taken == []
