"""Japanese is in no choice on Telegram, WhatsApp or the web while it is switched off (D154),
and a Japanese Telegram is spoken to in English; switched back on, it is in every choice again.

Every person here is made up for the test.
"""

import pytest
from aiogram.types import User

from bot.language import forget_all_chosen, language_of
from whatsapp.context import voice_for

from ..support.offered_choices import JAPANESE_NAME, labels_on_each_channel

JAPANESE_TELEGRAM = User(id=4242, is_bot=False, first_name="Made-up", language_code="ja")


@pytest.fixture(autouse=True)
def nothing_chosen() -> None:
    forget_all_chosen()


def test_japanese_is_in_no_choice_on_any_channel() -> None:
    labels = labels_on_each_channel()
    assert not any(JAPANESE_NAME in label for label in labels)
    assert "ja" not in labels


def test_a_japanese_telegram_and_a_saved_japanese_on_whatsapp_get_english() -> None:
    assert language_of(JAPANESE_TELEGRAM) == "en"
    assert voice_for("ja").language == "en"


@pytest.mark.usefixtures("japanese_on")
def test_switched_back_on_japanese_is_offered_and_spoken_again() -> None:
    labels = labels_on_each_channel()
    assert sum(JAPANESE_NAME in label for label in labels) == 3
    assert "ja" in labels  # the web's /api/me
    assert language_of(JAPANESE_TELEGRAM) == "ja"
    assert voice_for("ja").language == "ja"
