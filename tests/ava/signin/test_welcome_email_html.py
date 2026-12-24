"""The welcome email's words and HTML (D99): in each language and theme, the step left and
its days, WhatsApp only while it's on, one link to the web and one to the about page, no
code and no report link, and Resend sent both parts with the theme's logo. Nothing is sent."""

import base64
import html
import itertools
import json
import re
from typing import get_args

import httpx
import pytest

from ava.agreement import Language
from ava.content.sheet_tables import SheetTheme
from ava.deletion.unconnected import UNCONNECTED_LIFETIME
from ava.signin.email_html import LOGO_CONTENT_ID, welcome_email_html
from ava.signin.email_sender import SendingRefused, WelcomeEmail
from ava.signin.email_themes import THEMES, logo_png
from ava.signin.resend_sender import ResendSender, resend_welcome
from ava.signin.welcome_email import WELCOME_EMAILS, welcome_email_parts

WEB_URL = "https://yosan.example.com"
ABOUT_PAGE = "https://yosan.example.com/about"
LANGUAGES: list[Language] = list(get_args(Language))
EVERY_LOOK = list(itertools.product(LANGUAGES, SheetTheme))
DIGITS_RUN = re.compile(r"\d{4,}")  # anything that could be read as a code


def _welcome(
    language: Language = "en", theme: SheetTheme = SheetTheme.FF4, *, is_whatsapp_on: bool = False
) -> WelcomeEmail:
    return WelcomeEmail("dewi@example.com", language, theme, is_whatsapp_on=is_whatsapp_on)


@pytest.mark.parametrize(("language", "theme"), EVERY_LOOK)
def test_the_only_links_are_the_web_and_the_about_page(
    language: Language, theme: SheetTheme
) -> None:
    page = welcome_email_html(welcome_email_parts(_welcome(language, theme), WEB_URL))
    assert re.findall(r'href="([^"]+)"', page) == [WEB_URL, ABOUT_PAGE]
    assert "<button" not in page
    assert "/report" not in page


@pytest.mark.parametrize(("language", "theme"), EVERY_LOOK)
def test_the_welcome_carries_no_code(language: Language, theme: SheetTheme) -> None:
    parts = welcome_email_parts(_welcome(language, theme), WEB_URL)
    assert DIGITS_RUN.search(parts.text) is None
    assert DIGITS_RUN.search(parts.subject) is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_step_says_how_many_days_are_left_to_connect(language: Language) -> None:
    parts = welcome_email_parts(_welcome(language), WEB_URL)
    assert str(UNCONNECTED_LIFETIME.days) in parts.text
    assert "Telegram" in parts.text
    assert "**" not in parts.text
    assert "<strong" in welcome_email_html(parts)


@pytest.mark.parametrize("language", LANGUAGES)
def test_whatsapp_is_named_only_while_it_is_on(language: Language) -> None:
    off = welcome_email_parts(_welcome(language), WEB_URL)
    on = welcome_email_parts(_welcome(language, is_whatsapp_on=True), WEB_URL)
    assert "WhatsApp" not in off.text
    assert "WhatsApp" not in welcome_email_html(off)
    assert "WhatsApp" in on.text
    assert "WhatsApp" in welcome_email_html(on)


@pytest.mark.parametrize("theme", SheetTheme)
def test_each_theme_paints_the_welcome_in_its_own_colours(theme: SheetTheme) -> None:
    page = welcome_email_html(welcome_email_parts(_welcome("id", theme), WEB_URL))
    colours = THEMES[theme]
    for colour in (colours.page, colours.card, colours.ink, colours.highlight):
        assert f"background:{colour};" in page or f"color:{colour};" in page


def test_every_language_the_page_signs_up_in_has_welcome_words() -> None:
    assert sorted(WELCOME_EMAILS) == sorted(get_args(Language))


def test_the_footer_says_what_yosan_is_in_both_parts() -> None:
    parts = welcome_email_parts(_welcome(), WEB_URL)
    page = welcome_email_html(parts)
    assert f"{parts.about_link} {ABOUT_PAGE}" in parts.text
    assert html.escape(parts.never_asks) in page
    assert parts.never_asks in parts.text


@pytest.mark.parametrize("theme", SheetTheme)
def test_resend_gets_both_parts_and_the_themes_logo(theme: SheetTheme) -> None:
    sent = resend_welcome(_welcome("en", theme), WEB_URL)
    [attachment] = sent["attachments"]
    assert sent["to"] == ["dewi@example.com"]
    assert sent["subject"] == WELCOME_EMAILS["en"].subject
    assert sent["html"].startswith("<!DOCTYPE html>")
    assert attachment["content_id"] == LOGO_CONTENT_ID
    assert base64.b64decode(attachment["content"]) == logo_png(theme)


async def test_the_resend_sender_posts_the_welcome_once() -> None:
    posted: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        posted.append(json.loads(request.content)["subject"])
        return httpx.Response(200, json={"id": "welcome-1"})

    sender = ResendSender(
        "re_test", "Yosan <masuk@example.com>", WEB_URL, httpx.MockTransport(handler)
    )
    await sender.send_welcome(_welcome())
    assert posted == [WELCOME_EMAILS["en"].subject]


async def test_a_refused_welcome_raises_sending_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # noqa: ARG001 (httpx's handler shape)
        return httpx.Response(429, json={"name": "daily_quota_exceeded"})

    sender = ResendSender(
        "re_test", "Yosan <masuk@example.com>", WEB_URL, httpx.MockTransport(handler)
    )
    with pytest.raises(SendingRefused):
        await sender.send_welcome(_welcome())
