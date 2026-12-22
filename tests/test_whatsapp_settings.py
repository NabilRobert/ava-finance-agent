"""The WhatsApp service refuses to start unsafely (D72): every setting present, no placeholder
secret, and WAHA reachable only from this machine.

Copied from the finance tracker (financed-the-tracker, tests/test_channel_webhook.py at
f9482b5), for Yosan's setting names.
"""

import pytest

from tests.support.whatsapp_fixtures import API_KEY, WEBHOOK_KEY, settings_environment
from whatsapp.settings import CheckedSettings, SettingsError, WhatsAppSettings

GOOD_ENVIRONMENT = settings_environment()
REQUIRED_NAMES = ["WAHA_URL", "WAHA_API_KEY", "WAHA_WEBHOOK_HMAC_KEY", "AVA_CALLER_KEY"]
SECRET_NAMES = ["WAHA_API_KEY", "WAHA_WEBHOOK_HMAC_KEY"]


def checked(environment: dict[str, str]) -> CheckedSettings:
    # The process's own environment and .env are left out, so only these values count.
    settings = WhatsAppSettings.model_validate(environment)
    return settings.checked()


@pytest.mark.parametrize("name", REQUIRED_NAMES)
def test_the_service_refuses_to_start_without_each_setting(name: str) -> None:
    environment = {key: value for key, value in GOOD_ENVIRONMENT.items() if key != name}
    with pytest.raises(SettingsError, match=name):
        checked(environment)


@pytest.mark.parametrize("name", REQUIRED_NAMES)
def test_a_blank_setting_counts_as_missing(name: str) -> None:
    with pytest.raises(SettingsError, match=name):
        checked({**GOOD_ENVIRONMENT, name: "   "})


@pytest.mark.parametrize("name", SECRET_NAMES)
@pytest.mark.parametrize(
    "value", ["change-me", "change-me-please-a-long-enough-one-indeed", "short"]
)
def test_a_placeholder_or_short_secret_stops_startup(name: str, value: str) -> None:
    with pytest.raises(SettingsError, match=name):
        checked({**GOOD_ENVIRONMENT, name: value})


def test_a_secret_of_exactly_the_minimum_length_is_allowed() -> None:
    checked({**GOOD_ENVIRONMENT, "WAHA_API_KEY": "x" * 32})


def test_a_secret_one_short_of_the_minimum_stops_startup() -> None:
    with pytest.raises(SettingsError, match="WAHA_API_KEY"):
        checked({**GOOD_ENVIRONMENT, "WAHA_API_KEY": "x" * 31})


@pytest.mark.parametrize(
    "url",
    ["https://waha.example.com", "http://1.1.1.1:3000", "http://8.8.8.8", "not a url", "http://"],
)
def test_a_public_waha_url_stops_startup(url: str) -> None:
    with pytest.raises(SettingsError, match="WAHA_URL"):
        checked({**GOOD_ENVIRONMENT, "WAHA_URL": url})


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:3000", "http://localhost:3000", "http://waha:3000", "http://10.0.0.5:3000"],
)
def test_a_private_waha_url_is_allowed(url: str) -> None:
    assert checked({**GOOD_ENVIRONMENT, "WAHA_URL": url}).waha_url == url


def test_printing_the_settings_shows_no_secret() -> None:
    printed = repr(checked(GOOD_ENVIRONMENT))
    assert WEBHOOK_KEY not in printed
    assert API_KEY not in printed


def test_web_sign_up_is_off_unless_the_same_switch_says_on() -> None:
    """WEB_SIGNUP_ON, the line Yosan's API and the web read too (D94)."""
    assert WhatsAppSettings.model_validate(GOOD_ENVIRONMENT).checked().is_web_signup_on is False
    switched_on = {**GOOD_ENVIRONMENT, "WEB_SIGNUP_ON": "true"}
    assert WhatsAppSettings.model_validate(switched_on).checked().is_web_signup_on is True
