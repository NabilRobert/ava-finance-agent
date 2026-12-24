"""The HTML part of Yosan's emails: the sign-in code (D96) and the welcome (D99).

Email clients are not browsers, so this is written the way email has to be: a table
layout, every style inline, at most 600 px wide. Gmail drops <style> blocks and SVG, so
the logo is a PNG carried inside the email as a CID attachment, rather than fetched from
our server, which would make the email depend on it and on image blocking. The look is
the page's theme (`email_themes.py`): its colours, its logo, and its headline face named
first, with system faces after it, since no email client loads the web's fonts.

Both emails share one frame (`email_frame.html`: the logo, the headline and the footer)
and fill its middle with their own rows (`email_code_rows.html`, `email_welcome_rows.html`),
so neither copies the other's layout. In the code email the code is one text node, spaced
with CSS letter-spacing: a long-press or a double-click copies exactly the digits. A span
per digit or spaces between them would break copying. No button in either; the links are
plain small print. The words come only from the parts dataclasses, and this file escapes
every word it inserts. One template serves every theme; only the palette changes.
"""

import base64
import html
from importlib import resources
from string import Template
from typing import Protocol, TypedDict

from ava.content.sheet_tables import SheetTheme
from ava.signin.email_themes import THEMES, EmailTheme, logo_png, logo_size
from ava.signin.email_words import BOLD, SIGN_OFF, CodeEmailParts
from ava.signin.welcome_email import WelcomeEmailParts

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


class FramedParts(Protocol):
    """What the frame needs from either email's parts: the headline and the footer."""

    @property
    def language(self) -> str: ...
    @property
    def theme(self) -> SheetTheme: ...
    @property
    def headline(self) -> str: ...
    @property
    def highlight(self) -> str: ...
    @property
    def about(self) -> str: ...
    @property
    def about_link(self) -> str: ...
    @property
    def about_url(self) -> str: ...
    @property
    def never_asks(self) -> str: ...


def _layout(name: str) -> Template:
    """One of the layout files; in their own files because email HTML is long lines."""
    return Template(resources.files("ava.signin").joinpath(name).read_text("utf-8"))


FRAME = _layout("email_frame.html")
CODE_ROWS = _layout("email_code_rows.html")
WELCOME_ROWS = _layout("email_welcome_rows.html")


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


def _headline_html(parts: FramedParts, theme: EmailTheme) -> str:
    """The headline, escaped, with its phrase on the highlight (or plain, if it isn't in it)."""
    before, found, after = parts.headline.partition(parts.highlight)
    if not found:
        return html.escape(parts.headline)
    mark = f"background:{theme.highlight};border-radius:8px;padding:0 6px;"
    return f"{_unbroken(before)}{_unbroken(found, mark)}{_unbroken(after)}"


def _bold_html(marked: str, theme: EmailTheme) -> str:
    """`marked`, escaped, with its **bold** words in the ink colour."""
    strong = f'<strong style="color:{theme.ink};">\\1</strong>'
    return BOLD.sub(strong, html.escape(marked))


def _link_html(url: str, words: str, theme: EmailTheme) -> str:
    """A plain underlined link in the ink colour, never a button."""
    style = f"color:{theme.ink};text-decoration:underline;"
    return f'<a href="{html.escape(url)}" style="{style}">{html.escape(words)}</a>'


def _stray_html(parts: CodeEmailParts, theme: EmailTheme) -> str:
    """The line for someone who didn't ask, escaped: the report link, or, while reports are
    off, that they can ignore the email."""
    if parts.report_url is None:
        return html.escape(parts.ignore)
    link = _link_html(parts.report_url, parts.report_link, theme)
    return f"{html.escape(parts.not_asked)} {link}"


def _framed(parts: FramedParts, theme: EmailTheme, body_rows: str) -> str:
    """The whole page: the frame around `body_rows`, which are already filled and escaped."""
    logo_width, logo_height = logo_size(parts.theme)
    return FRAME.substitute(
        theme.model_dump(exclude={"display_font"}),
        language=parts.language,
        headline=html.escape(parts.headline),
        headline_html=_headline_html(parts, theme),
        headline_font=html.escape(f"'{theme.display_font}', {SANS}"),
        body_rows=body_rows,
        about=html.escape(parts.about),
        about_link=html.escape(parts.about_link),
        about_url=html.escape(parts.about_url),
        never_asks=html.escape(parts.never_asks),
        sign_off=SIGN_OFF,
        logo_id=LOGO_CONTENT_ID,
        logo_width=logo_width,
        logo_height=logo_height,
        sans=SANS,
    )


def code_email_html(parts: CodeEmailParts) -> str:
    """The code email's HTML body, in its theme; its logo is `logo_attachment(parts.theme)`."""
    theme = THEMES[parts.theme]
    rows = CODE_ROWS.substitute(
        theme.model_dump(exclude={"display_font"}),
        code=html.escape(parts.code),
        note_html=_bold_html(parts.note, theme),
        stray_html=_stray_html(parts, theme),
        sign_off=SIGN_OFF,
        sans=SANS,
        mono=MONO,
    )
    return _framed(parts, theme, rows)


def welcome_email_html(parts: WelcomeEmailParts) -> str:
    """The welcome email's HTML body, in its theme; its logo is `logo_attachment(parts.theme)`."""
    theme = THEMES[parts.theme]
    rows = WELCOME_ROWS.substitute(
        theme.model_dump(exclude={"display_font"}),
        step_html=_bold_html(parts.step, theme),
        open_html=_link_html(parts.web_url, parts.open_link, theme),
        sign_off=SIGN_OFF,
        sans=SANS,
    )
    return _framed(parts, theme, rows)


def logo_attachment(theme: SheetTheme) -> ResendAttachment:
    """The theme's logo as an inline attachment, which the HTML shows by its content id."""
    return ResendAttachment(
        content=base64.b64encode(logo_png(theme)).decode("ascii"),
        filename=LOGO_FILENAME,
        content_type="image/png",
        content_id=LOGO_CONTENT_ID,
    )
