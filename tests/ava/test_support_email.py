"""One rule for the address people are told to write to: AVA_OPERATOR_CONTACT when it is an
email, for the bot and WhatsApp alike; anything else counts as not set."""

import pytest

from ava.support_email import read_support_email
from bot.settings import BotSettings
from whatsapp.settings import WhatsAppSettings

from ..support.ava_client import SUPPORT_EMAIL


def test_the_agreements_contact_is_the_support_email_when_it_is_an_address() -> None:
    assert read_support_email(f" {SUPPORT_EMAIL} ") == SUPPORT_EMAIL


@pytest.mark.parametrize("contact", [None, "", "  ", "CHANGE_ME", "0812 0000 0000", "@operator"])
def test_a_contact_that_is_no_email_counts_as_not_set(contact: str | None) -> None:
    assert read_support_email(contact) is None


def test_both_chats_read_it_from_the_agreements_own_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AVA_OPERATOR_CONTACT", SUPPORT_EMAIL)
    assert BotSettings().support_email == SUPPORT_EMAIL
    assert WhatsAppSettings().support_email == SUPPORT_EMAIL
