"""A command with one wrong letter on WhatsApp (D158): "lapot" is asked about, run nowhere
and sent to no model. Everything that reads the message by code comes first, and so does
whatever Yosan is waiting for: a name, an open draft, a report's text, a settings answer."""

import pytest

from bot.report_lines import ID as REPORT_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import ANSWER, CountedModel

REPORT_ASKED = "Maksudmu “lapor”? Balas “lapor” untuk melaporkan masalah atau mengusulkan ide."
HELP_ASKED = "Maksudmu “bantuan”? Balas “bantuan” untuk melihat semua yang bisa Yosan lakukan."
SETTINGS_ASKED = (
    "Maksudmu “pengaturan”? Balas “pengaturan” untuk mengubah bahasa, mata uang utama, "
    "atau zona waktu."
)
QUESTION_START = "Maksudmu"


@pytest.mark.parametrize(
    ("typed", "asked"),
    [
        ("lapot", REPORT_ASKED),
        ("Lapro!", REPORT_ASKED),
        ("bantuna", HELP_ASKED),
        ("pengaturn", SETTINGS_ASKED),
        ("setings", SETTINGS_ASKED.replace("pengaturan", "settings")),
    ],
)
async def test_a_command_with_one_wrong_letter_is_asked_about_and_costs_no_model_call(
    databases: Databases, typed: str, asked: str
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(databases.app, counted.model(), is_reports_on=True) as chat:
        assert await chat.say(lid, typed) == [asked]  # no rating line under it either
    assert counted.calls == 0


async def test_the_command_is_not_run_on_the_guess_but_on_the_answer(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "lapot")
        entry = await chat.say(lid, "kopi 35rb")  # an entry, not a report's text
        await chat.say(lid, "batal")
        asked = await chat.say(lid, "lapor")
    assert "kopi" in entry[-1].lower()
    assert asked[-1].startswith(REPORT_ID.ask_kind)


@pytest.mark.parametrize("word", ["lapar", "rapor", "repot"])
async def test_a_real_word_goes_on_to_ask_as_before(databases: Databases, word: str) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model(), is_reports_on=True) as chat:
        answered = await chat.say(lid, word)
    assert ANSWER in answered[-1]


async def test_an_amount_beside_it_makes_it_an_entry(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        [card] = await chat.say(lid, "lapot 20rb")
    assert "lapot" in card.lower() and QUESTION_START not in card


async def test_a_name_waited_for_takes_the_word_as_the_name(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "25rb")
        [card] = await chat.say(lid, "lapot")
    assert "lapot" in card.lower() and QUESTION_START not in card


async def test_a_draft_waiting_for_ya_is_not_asked_over(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model(), is_reports_on=True) as chat:
        await chat.say(lid, "kopi 35rb")
        answered = await chat.say(lid, "lapot")
    assert not any(QUESTION_START in text for text in answered)


async def test_a_report_being_written_takes_the_word_as_its_text(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "lapor")
        await chat.say(lid, "1")
        shown = await chat.say(lid, "lapot")
    assert REPORT_ID.confirm.format(text="lapot") in shown[-1]


async def test_an_open_settings_question_is_asked_again_instead(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "pengaturan")
        answered = await chat.say(lid, "lapot")
    assert not any(QUESTION_START in text for text in answered)


async def test_a_stranger_or_someone_owing_the_agreement_is_not_asked(databases: Databases) -> None:
    _, owing = await connected_person(databases.app, has_accepted=False)
    async with talk(databases.app, is_reports_on=True) as chat:
        for lid in (new_lid(), owing):
            answered = await chat.say(lid, "lapot")
            assert not any(QUESTION_START in text for text in answered)


async def test_with_reports_off_lapor_is_never_offered(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        assert not any(QUESTION_START in text for text in await chat.say(lid, "lapot"))
        assert await chat.say(lid, "bantuna") == [HELP_ASKED]


async def test_a_slash_word_still_gets_the_whole_help_list(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        assert await chat.say(lid, "/lapot") == await chat.say(lid, "bantuan")
