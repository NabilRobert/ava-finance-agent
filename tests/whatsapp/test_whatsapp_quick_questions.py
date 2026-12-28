"""D125 on WhatsApp: Telegram's quick-question buttons are typed words here. "bulan ini"
asks this month's spending, and code answers it: the test's model fails if called."""

import pytest

from ..conftest import Databases
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


async def test_a_quick_word_is_answered_by_code_with_no_model(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "bulan ini")
    assert heard[-1].startswith("Belum ada pengeluaran yang dicatat untuk 1")


async def test_a_quick_word_in_another_language_asks_in_the_persons_language(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "by category")
    assert heard[-1].startswith("Belum ada pengeluaran yang dicatat untuk 1")


async def test_a_quick_word_inside_a_sentence_is_not_a_quick_question(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "bulan ini makan 25rb")
    assert not heard[-1].startswith("Belum ada pengeluaran")  # an entry's draft instead


@pytest.mark.parametrize(
    ("typed", "word"),
    [
        ("Bulan ini?", "bulan ini"),
        ("per kategori?", "per kategori"),
        ("by category？", "by category"),
        ("今月?", "今月"),
        ("sisa??", "sisa"),
    ],
)
async def test_a_quick_word_asked_with_a_question_mark_is_still_the_quick_question(
    databases: Databases, typed: str, word: str
) -> None:
    """Bug 160: "Bulan ini?" went to the model, which the test's model refuses. The first
    line is compared: the day's first answer alone carries the rating line (D128)."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        asked, plain = await chat.say(lid, typed), await chat.say(lid, word)
    assert asked[-1].partition("\n")[0] == plain[-1].partition("\n")[0]
    assert asked[-1].startswith("Belum ada")  # code's reply: a new person has no entries


async def test_a_question_mark_alone_is_still_help(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        alone, bare = await chat.say(lid, "?"), await chat.say(lid, "bantuan")
    assert alone == bare
