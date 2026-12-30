"""The WhatsApp service's settings, which refuse to start rather than run unsafely (D72).

A missing, blank or placeholder secret stops startup, so signature checks can never be
quietly off. A WAHA address that isn't private stops it too: an exposed WAHA API is someone
else's control of the number, and bots have done exactly that to exposed WAHA servers.

Adapted from the finance tracker (financed-the-tracker, tracker/channel/settings.py at
f9482b5): the same checks, read the way Yosan's other services read theirs (pydantic
settings, from the environment or .env), with Yosan's names.
"""

import ipaddress
from dataclasses import dataclass, field
from typing import Final
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.plans.start_date import PlansStartOn
from ava.support_email import SupportEmail

MIN_SECRET_CHARS: Final = 32  # WAHA's alert asks for 64 for its API key; 32 random is a floor.
PLACEHOLDER_PREFIX: Final = "change-me"


class SettingsError(Exception):
    """A setting is missing or unsafe. The message says which one and what to do."""


class WhatsAppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    waha_url: str | None = Field(default=None, validation_alias="WAHA_URL")
    waha_session: str = Field(default="default", validation_alias="WAHA_SESSION")
    waha_api_key: str | None = Field(default=None, validation_alias="WAHA_API_KEY", repr=False)
    webhook_key: str | None = Field(
        default=None, validation_alias="WAHA_WEBHOOK_HMAC_KEY", repr=False
    )
    ava_url: str = Field(default="http://127.0.0.1:8000", validation_alias="AVA_URL")
    caller_key: str | None = Field(default=None, validation_alias="AVA_CALLER_KEY", repr=False)
    # The web app's address, for the "web" word's sign-in link (D30), as the bot has it.
    web_url: str = Field(default="http://127.0.0.1:8080", validation_alias="AVA_WEB_URL")
    # Web sign-up's switch (D94), the same line Yosan's API and the web read: while it is
    # on, a failed code's reply also points a web sign-up to the Connect page (D87).
    web_signup_on: bool = Field(default=False, validation_alias="WEB_SIGNUP_ON")
    # Reports' switch (D98), the same line Ava, the web and the bot read: off, "lapor" is an
    # ordinary message.
    reports_on: bool = Field(default=False, validation_alias="REPORTS_ON")
    # Whether "aset" works (D51): the same line the bot reads for /aset, so assets open on
    # both chats together. Off, "aset" gets help.
    assets_open: bool = Field(default=False, validation_alias="BOT_ASSETS_OPEN")
    # The email help and a few replies end with, from the agreement's contact (support_email.py).
    support_email: SupportEmail = Field(default=None, validation_alias="AVA_OPERATOR_CONTACT")
    # The day plans start (D129), the same line Ava and the web read. Set, a newcomer hears the
    # price before agreeing (D160), even while the day is still ahead.
    plans_start_on: PlansStartOn = Field(
        default=None, validation_alias=AliasChoices("AVA_PLANS_START_ON", "PLANS_START_ON")
    )

    def checked(self) -> "CheckedSettings":
        """The settings once every one is present and safe; raises SettingsError otherwise."""
        waha_url = _required(self.waha_url, "WAHA_URL")
        if not is_private_address(waha_url):
            raise SettingsError(
                "WAHA_URL isn't private: WAHA must only be reachable from this machine."
            )
        return CheckedSettings(
            waha_url=waha_url.rstrip("/"),
            waha_session=self.waha_session,
            waha_api_key=_secret(self.waha_api_key, "WAHA_API_KEY"),
            webhook_key=_secret(self.webhook_key, "WAHA_WEBHOOK_HMAC_KEY"),
            ava_url=self.ava_url,
            caller_key=_required(self.caller_key, "AVA_CALLER_KEY"),
            web_url=self.web_url,
            is_web_signup_on=self.web_signup_on,
            is_reports_on=self.reports_on,
            is_assets_open=self.assets_open,
            support_email=self.support_email,
            is_offer_told=self.plans_start_on is not None,
        )


@dataclass(frozen=True)
class CheckedSettings:
    """Every value present and checked: what the app is built from."""

    waha_url: str
    waha_session: str
    waha_api_key: str = field(repr=False)
    webhook_key: str = field(repr=False)
    ava_url: str
    caller_key: str = field(repr=False)
    web_url: str
    is_web_signup_on: bool = False  # WEB_SIGNUP_ON (D94)
    is_reports_on: bool = False  # REPORTS_ON (D98)
    is_assets_open: bool = False  # BOT_ASSETS_OPEN (D51)
    support_email: str | None = None  # AVA_OPERATOR_CONTACT; None: not set, or no email
    is_offer_told: bool = False  # PLANS_START_ON is set: newcomers hear the price (D160)


def _required(value: str | None, name: str) -> str:
    if not value or not value.strip():
        raise SettingsError(f"{name} is not set: add it to .env, or the service won't start.")
    return value


def _secret(value: str | None, name: str) -> str:
    secret = _required(value, name)
    if secret.startswith(PLACEHOLDER_PREFIX) or len(secret) < MIN_SECRET_CHARS:
        raise SettingsError(f"{name} looks like a placeholder: set a random value in .env.")
    return secret


def is_private_address(url: str) -> bool:
    """True for loopback, a private IP, or a one-word container name such as `waha`."""
    host = urlsplit(url).hostname
    if not host:
        return False
    if "." not in host and ":" not in host:
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False
