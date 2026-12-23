"""The sign-in code email's HTML part (D96): in each language and theme, the code as one
copyable string, the theme's logo carried inside the email, no button, and two small
links: "Report it" with a one-time token that is never the code (D97), and "What is
Yosan?". Nothing is sent."""

import base64
import html
import itertools
import re

import pytest

from ava.content.sheet_tables import SheetTheme
from ava.signin.email_html import LOGO_CONTENT_ID, code_email_html
from ava.signin.email_sender import CodeEmail
from ava.signin.email_themes import THEMES, logo_png
from ava.signin.email_words import CODE_EMAILS, code_email_parts
from ava.signin.resend_sender import resend_email

CODE = "482913"
LANGUAGES = sorted(CODE_EMAILS)
EVERY_LOOK = list(itertools.product(LANGUAGES, SheetTheme))  # each language in each theme
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WEB_URL = "https://yosan.example.com/"  # a trailing slash, as a setting may have
ABOUT_PAGE = "https://yosan.example.com/about"
REPORT_TOKEN = "kH3v-made-up-report-token_9QxZ"  # noqa: S105 (a made-up test token)
REPORT_PAGE = f"https://yosan.example.com/report#{REPORT_TOKEN}"


def _email(
    language: str, theme: SheetTheme = SheetTheme.FF4, report_token: str | None = REPORT_TOKEN
) -> CodeEmail:
    return CodeEmail("rina@example.com", CODE, 10, language, theme, report_token)


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_sends_an_html_part_beside_the_plain_text(language: str) -> None:
    sent = resend_email(_email(language), WEB_URL)
    words = CODE_EMAILS[language]
    assert sent["html"].startswith("<!DOCTYPE html>")
    assert f'lang="{language}"' in sent["html"]
    assert html.escape(words.not_asked) in sent["html"]
    assert words.not_asked in sent["text"]
    assert "**" not in sent["text"]


@pytest.mark.parametrize(("language", "theme"), EVERY_LOOK)
def test_the_code_appears_once_as_one_unbroken_string(language: str, theme: SheetTheme) -> None:
    page = code_email_html(code_email_parts(_email(language, theme), WEB_URL))
    assert page.count(CODE) == 1
    # Alone between its tags: no span per digit and no spaces, which would break copying.
    assert re.search(rf">{CODE}</td>", page)


@pytest.mark.parametrize(("language", "theme"), EVERY_LOOK)
def test_the_links_are_report_it_and_what_is_yosan_and_there_is_no_button(
    language: str, theme: SheetTheme
) -> None:
    parts = code_email_parts(_email(language, theme), WEB_URL)
    page = code_email_html(parts)
    assert re.findall(r'href="([^"]*)"', page) == [REPORT_PAGE, ABOUT_PAGE]
    assert f">{html.escape(parts.report_link)}</a>" in page
    assert f">{html.escape(parts.about_link)}</a>" in page
    assert "<button" not in page
    assert f"{parts.about_link} {ABOUT_PAGE}" in parts.text


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_report_link_carries_its_token_and_never_the_code(language: str) -> None:
    parts = code_email_parts(_email(language), WEB_URL)
    report_links = [link for link in re.findall(r"https://\S+", parts.text) if "/report" in link]
    assert report_links == [REPORT_PAGE]
    for link in [*report_links, *re.findall(r'href="([^"]*)"', code_email_html(parts))]:
        assert CODE not in link
    # After the #, so the browser never sends the token to a server or in a Referer.
    assert parts.report_url == REPORT_PAGE
    assert f"{parts.not_asked} {parts.report_link}: {REPORT_PAGE}" in parts.text


@pytest.mark.parametrize("language", LANGUAGES)
def test_without_a_token_the_email_says_to_ignore_it_and_has_no_report_link(
    language: str,
) -> None:
    """Reports are off (REPORTS_ON), so the email keeps D96's line instead."""
    parts = code_email_parts(_email(language, report_token=None), WEB_URL)
    page = code_email_html(parts)
    assert re.findall(r'href="([^"]*)"', page) == [ABOUT_PAGE]
    assert html.escape(parts.ignore) in page
    assert parts.ignore in parts.text
    assert "/report" not in parts.text


@pytest.mark.parametrize("theme", SheetTheme)
def test_the_themes_logo_is_attached_inline_and_shown_by_its_content_id(
    theme: SheetTheme,
) -> None:
    sent = resend_email(_email("en", theme), WEB_URL)
    [attachment] = sent["attachments"]
    assert attachment["content_id"] == LOGO_CONTENT_ID
    assert attachment["content_type"] == "image/png"
    assert base64.b64decode(attachment["content"]) == logo_png(theme)
    assert f'src="cid:{LOGO_CONTENT_ID}"' in sent["html"]


@pytest.mark.parametrize("theme", SheetTheme)
def test_each_theme_ships_its_own_logo(theme: SheetTheme) -> None:
    assert logo_png(theme).startswith(PNG_SIGNATURE)
    others = [logo_png(other) for other in SheetTheme if other != theme]
    assert logo_png(theme) not in others


@pytest.mark.parametrize("theme", SheetTheme)
def test_each_theme_paints_the_email_in_its_own_colours(theme: SheetTheme) -> None:
    page = code_email_html(code_email_parts(_email("id", theme), WEB_URL))
    colours = THEMES[theme]
    for colour in (colours.page, colours.card, colours.ink, colours.highlight):
        assert f"background:{colour};" in page or f"color:{colour};" in page
    assert html.escape(f"'{colours.display_font}'") in page


def test_the_headline_phrase_sits_on_the_highlight_and_stays_whole() -> None:
    page = code_email_html(code_email_parts(_email("id"), WEB_URL))
    assert re.search(r'<span style="white-space:nowrap;background:[^"]+">Kode masuk</span>', page)
    assert '<span style="white-space:nowrap;">Yosan-mu</span>' in page


def test_the_bold_words_are_bold_in_html_and_plain_in_text() -> None:
    parts = code_email_parts(_email("en"), WEB_URL)
    assert "<strong" in code_email_html(parts) and ">10 minutes</strong>" in code_email_html(parts)
    assert "It works for 10 minutes, once." in parts.text


def test_another_language_gets_the_indonesian_email() -> None:
    parts = code_email_parts(_email("fr"), WEB_URL)
    assert parts.language == "id"
    assert parts.subject == f"Kode masuk Yosan: {CODE}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_footer_says_what_yosan_is_and_never_to_share_the_code(language: str) -> None:
    sent = resend_email(_email(language), WEB_URL)
    words = CODE_EMAILS[language]
    for line in (words.about, words.never_asks):
        assert html.escape(line) in sent["html"]
        assert line in sent["text"]
