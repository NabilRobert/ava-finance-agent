"""D125 on WhatsApp: Telegram's quick-question buttons are typed words here. "bulan ini"
asks this month's spending, and code answers it: the test's model fails if called."""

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
