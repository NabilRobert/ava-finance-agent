"""Japanese is in no choice on Telegram or WhatsApp while it is switched off (D154), and a
Japanese Telegram is spoken to in English; switched back on, it is in every choice again.

Every person here is made up for the test.
"""

import pytest
from aiogram.types import User

from bot.language import forget_all_chosen, language_of
from bot.replies import lines_in
from bot.setup import step
from bot.sheet_cards import language_buttons
from whatsapp.chat_state import SetupQuestion
from whatsapp.context import voice_for
from whatsapp.first_setup import labels_of

JAPANESE_NAME = "日本語"
JAPANESE_TELEGRAM = User(id=4242, is_bot=False, first_name="Made-up", language_code="ja")


def _choices_on_each_channel() -> list[str]:
    """Every language label a person is offered: Telegram's setup and sheet, WhatsApp's setup."""
    _, setup_buttons = step([], lines_in("en"))
    sheet_buttons = language_buttons()
    whatsapp_setup = labels_of(SetupQuestion(asked_at=0.0, language="en"))
    labels = [button.text for row in setup_buttons.inline_keyboard for button in row]
    labels += [button.text for row in sheet_buttons.inline_keyboard for button in row]
    return [*labels, *whatsapp_setup]


@pytest.fixture(autouse=True)
def nothing_chosen() -> None:
    forget_all_chosen()


def test_japanese_is_in_no_choice_on_telegram_or_whatsapp() -> None:
    assert not any(JAPANESE_NAME in label for label in _choices_on_each_channel())


def test_a_japanese_telegram_and_a_saved_japanese_on_whatsapp_get_english() -> None:
    assert language_of(JAPANESE_TELEGRAM) == "en"
    assert voice_for("ja").language == "en"


@pytest.mark.usefixtures("japanese_on")
def test_switched_back_on_japanese_is_offered_and_spoken_again() -> None:
    labels = _choices_on_each_channel()
    assert sum(JAPANESE_NAME in label for label in labels) == 3
    assert language_of(JAPANESE_TELEGRAM) == "ja"
    assert voice_for("ja").language == "ja"
