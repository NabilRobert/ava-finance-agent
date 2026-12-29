"""Every language a person is offered on the three channels (D154), for the tests of the
Japanese switch: Telegram's setup and sheet buttons, WhatsApp's numbered setup, and the list
the web's /api/me sends its pickers."""

from bot.language import offered
from bot.replies import lines_in
from bot.setup import step
from bot.sheet_cards import language_buttons
from whatsapp.chat_state import SetupQuestion
from whatsapp.first_setup import labels_of

JAPANESE_NAME = "日本語"


def labels_on_each_channel() -> list[str]:
    _, setup_buttons = step([], lines_in("en"))
    labels = [button.text for row in setup_buttons.inline_keyboard for button in row]
    labels += [button.text for row in language_buttons().inline_keyboard for button in row]
    labels += labels_of(SetupQuestion(asked_at=0.0, language="en"))
    return [*labels, *offered()]  # offered(): what /api/me sends the web (routes/account.py)
