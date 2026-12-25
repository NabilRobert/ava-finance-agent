"""The setup's time zone question reads a zone named by its offset or by its city in Latin
letters, never as an expense (bug hunts 115, 118); an offset two zones share, or none has,
is asked again."""

from datetime import UTC, datetime

import pytest

from bot.setup import TIME_ZONE_CODES
from whatsapp.chat_state import SetupQuestion
from whatsapp.first_setup import question_text, read_message
from whatsapp.gateway import IncomingMessage
from whatsapp.setup_lines import SETUP_LINES

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_talk import talk

ZONE_LABELS_JA = ("WIB (ジャカルタ)", "WITA (マカッサル)", "WIT (ジャヤプラ)", "JST (東京)")
# The list's places, as TIME_ZONE_CODES orders them.
PLACE = {code: place for place, code in enumerate(TIME_ZONE_CODES, start=1)}


def _message(text: str) -> IncomingMessage:
    return IncomingMessage("false_x@c.us_1", "x@c.us", text, datetime.now(UTC))


def _read(text: str) -> tuple[str, int | None]:
    reading = read_message(_message(text), ZONE_LABELS_JA, TIME_ZONE_CODES)
    return reading.kind, reading.number


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("GMT+7", "WIB"),
        ("gmt +8", "WITA"),
        ("GMT +8", "WITA"),
        ("UTC+07:00", "WIB"),
        ("+7", "WIB"),
        ("+ 8", "WITA"),
        ("WIB", "WIB"),
        ("JST", "JST"),
        ("Tokyo", "JST"),
        ("jakarta", "WIB"),
        ("Makassar", "WITA"),
        ("JAYAPURA", "WIT"),
    ],
)
def test_a_zone_named_by_offset_code_or_latin_city_is_an_answer(text: str, code: str) -> None:
    assert _read(text) == ("answer", PLACE[code])


def test_an_offset_two_zones_share_is_asked_again_not_guessed() -> None:
    assert _read("UTC+9")[0] == "not_an_answer"  # WIT (Jayapura) and JST (Tokyo)


@pytest.mark.parametrize("text", ["GMT+3", "GMT-5", "-5", "UTC+12:00"])
def test_an_offset_no_zone_has_is_asked_again_not_read_as_an_entry(text: str) -> None:
    assert _read(text)[0] == "not_an_answer"


def test_a_number_without_a_sign_is_still_an_entry_at_the_zone_question() -> None:
    assert _read("75")[0] == "entry"


def test_offsets_and_latin_cities_are_read_only_at_the_zone_question() -> None:
    assert read_message(_message("GMT+7"), ("Rupiah (Rp)", "Yen (¥)")).kind == "entry"


def test_the_zone_question_shows_the_currencys_zone_as_its_default() -> None:
    assert "JST" in question_text(SetupQuestion(0.0, "ja", ("ja", "JPY")))


async def test_an_offset_at_the_language_question_is_not_read_as_a_language(
    databases: Databases,
) -> None:
    """Before the zone question an offset is no answer: "GMT+7" carries a digit, so the setup
    closes and it is read as a message, rather than picking the first language."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        heard = await chat.say(lid, "GMT+7")
    currency_questions = [lines.currency_question for lines in SETUP_LINES.values()]
    assert not any(text.startswith(tuple(currency_questions)) for text in heard)
