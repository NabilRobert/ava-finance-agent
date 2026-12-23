"""The HTML part of the sign-in code email (D96), built from `email_words.py`'s words.

Email clients are not browsers, so this is written the way email has to be: a table
layout, every style inline, at most 600 px wide. Gmail drops <style> blocks and SVG, so
the logo is a PNG carried inside the email as a CID attachment, rather than fetched from
our server, which would make the email depend on it and on image blocking. The look is
the page's theme (`email_themes.py`): its colours, its logo, and its headline face named
first, with system faces after it, since no email client loads the web's fonts.

The code is one text node, spaced with CSS letter-spacing: a long-press or a double-click
copies exactly the digits. A span per digit or spaces between them would break copying.
No button, and two links in the small print: "Report it" (D97, only for an inbox on an
account while reports are on) and "What is Yosan?" (D96). The layout is
`email_code.html`; the words come only from `CodeEmailParts`, and this file escapes every
word it inserts. One template serves every theme; only the palette changes.
"""

import base64
import html
from importlib import resources
from string import Template
from typing import TypedDict

from ava.content.sheet_tables import SheetTheme
from ava.signin.email_themes import THEMES, EmailTheme, logo_png, logo_size
from ava.signin.email_words import BOLD, SIGN_OFF, CodeEmailParts

LOGO_CONTENT_ID = "yosan-logo"  # the HTML's `cid:` and the attachment's content_id
LOGO_FILENAME = "yosan.png"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', 'Courier New', monospace"


class ResendAttachment(TypedDict):
    """One item of Resend's `attachments`; `content_id` makes it an inline image."""

    content: str  # base64
    filename: str
    content_type: str
    content_id: str


# The layout, in its own file because email HTML is long lines of inline styles.
PAGE = Template(resources.files("ava.signin").joinpath("email_code.html").read_text("utf-8"))


def _unbroken(words: str, style: str = "") -> str:
    """`words`, escaped, in a span a phone won't break ("Yosan-mu", not "Yosan-" then "mu").
    The spaces around it stay outside, so the headline can still wrap between its parts."""
    stripped = words.strip()
    if not stripped:
        return words
    lead = words[: len(words) - len(words.lstrip())]
    trail = words[len(words.rstrip()) :]
    span = f'<span style="white-space:nowrap;{style}">{html.escape(stripped)}</span>'
    return f"{lead}{span}{trail}"


def _headline_html(parts: CodeEmailParts, theme: EmailTheme) -> str:
    """The headline, escaped, with its phrase on the highlight (or plain, if it isn't in it)."""
    before, found, after = parts.headline.partition(parts.highlight)
    if not found:
        return html.escape(parts.headline)
    mark = f"background:{theme.highlight};border-radius:8px;padding:0 6px;"
    return f"{_unbroken(before)}{_unbroken(found, mark)}{_unbroken(after)}"


def _note_html(parts: CodeEmailParts, theme: EmailTheme) -> str:
    """The note, escaped, with its **bold** words in the ink colour."""
    strong = f'<strong style="color:{theme.ink};">\\1</strong>'
    return BOLD.sub(strong, html.escape(parts.note))


def _stray_html(parts: CodeEmailParts, theme: EmailTheme) -> str:
    """The line for someone who didn't ask, escaped: the report link, or, while reports are
    off, that they can ignore the email."""
    if parts.report_url is None:
        return html.escape(parts.ignore)
    link = (
        f'<a href="{html.escape(parts.report_url)}" '
        f'style="color:{theme.ink};text-decoration:underline;">'
        f"{html.escape(parts.report_link)}</a>"
    )
    return f"{html.escape(parts.not_asked)} {link}"


def code_email_html(parts: CodeEmailParts) -> str:
    """The whole HTML body for `parts`, in its theme; the logo it shows is
    `logo_attachment(parts.theme)`."""
    theme = THEMES[parts.theme]
    logo_width, logo_height = logo_size(parts.theme)
    return PAGE.substitute(
        theme.model_dump(exclude={"display_font"}),
        language=parts.language,
        headline=html.escape(parts.headline),
        headline_html=_headline_html(parts, theme),
        headline_font=html.escape(f"'{theme.display_font}', {SANS}"),
        code=html.escape(parts.code),
        note_html=_note_html(parts, theme),
        stray_html=_stray_html(parts, theme),
        about=html.escape(parts.about),
        about_link=html.escape(parts.about_link),
        about_url=html.escape(parts.about_url),
        never_asks=html.escape(parts.never_asks),
        sign_off=SIGN_OFF,
        logo_id=LOGO_CONTENT_ID,
        logo_width=logo_width,
        logo_height=logo_height,
        sans=SANS,
        mono=MONO,
    )


def logo_attachment(theme: SheetTheme) -> ResendAttachment:
    """The theme's logo as an inline attachment, which the HTML shows by its content id."""
    return ResendAttachment(
        content=base64.b64encode(logo_png(theme)).decode("ascii"),
        filename=LOGO_FILENAME,
        content_type="image/png",
        content_id=LOGO_CONTENT_ID,
    )
