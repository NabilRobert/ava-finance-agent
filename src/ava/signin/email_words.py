"""The words of the sign-in code email, in the page's three languages (D74, D86, D96).

One set of words makes both parts of the email: the plain text (for clients that block
HTML, and for spam filters) and the HTML (`email_html.py`), so the two always say the same.
There is no button and no sign-in link: the code is typed on the page that asked for it,
and a code email with a sign-in button looks like phishing (D96). The code is in the
subject too, so it shows in a phone's notification. Then "Didn't ask for a code? Report
it": a link with a one-time report token, never the code, to a page where the owner says
what happened; codes to the address pause for a day while the admin looks (D97). The
token sits after `#`, so browsers never send it to a server or in a Referer; the page
posts it. While reports are off (REPORTS_ON) the email has no token and keeps D96's
"You can ignore this email" instead. Then a small footer: what Yosan is (in the
agreement's own words) with a link to the web app's page about it, and that Yosan never
asks for a code, the usual way a code is tricked out of someone. Both links are plain small print.

`**two stars**` around words make them bold in the HTML; the plain text drops the stars.
"""

import re
from dataclasses import dataclass

from ava.content.sheet_tables import SheetTheme
from ava.signin.email_sender import CodeEmail

DEFAULT_LANGUAGE = "id"  # Yosan's first language, if a code is ever asked for in another
SIGN_OFF = "Yosan"  # the product's name, the same in every language
BOLD = re.compile(r"\*\*(.+?)\*\*")
ABOUT_PATH = "/about"  # the web app's public "What is Yosan" page (D96)
REPORT_PATH = "/report"  # the web app's public page that uses a report token (D97)


@dataclass(frozen=True)
class CodeEmailWords:
    subject: str  # with {code}
    headline: str
    highlight: str  # the phrase of `headline` shown on a highlight, as in the design
    note: str  # how long the code works and where to type it; with {minutes}, and **bold**
    ignore: str  # "Didn't ask for a code? You can ignore this email.": reports are off
    not_asked: str  # "Didn't ask for a code?", before the report link
    report_link: str  # the words of the report link
    about: str  # the footer: what Yosan is
    about_link: str  # the words of the link to the about page
    never_asks: str  # the footer: Yosan never asks for the code, so don't share it


@dataclass(frozen=True)
class CodeEmailParts:
    language: str
    theme: SheetTheme
    subject: str
    headline: str
    highlight: str
    code: str
    note: str  # still marked with **bold**; email_html.py turns it into <strong>
    ignore: str
    not_asked: str
    report_link: str
    report_url: str | None  # with the one-time token after the #; None: reports are off
    about: str
    about_link: str
    about_url: str
    never_asks: str
    text: str  # the whole plain-text body


CODE_EMAILS = {
    "id": CodeEmailWords(
        subject="Kode masuk Yosan: {code}",
        headline="Kode masuk Yosan-mu",
        highlight="Kode masuk",
        note="Kode ini berlaku **{minutes} menit** dan hanya bisa dipakai **sekali**. "
        "Ketik di halaman yang memintanya.",
        ignore="Tidak merasa meminta kode? Abaikan saja email ini.",
        not_asked="Tidak merasa meminta kode?",
        report_link="Laporkan",
        about="Yosan adalah pembantu catatan keuangan Anda, di Telegram dan web.",
        about_link="Apa itu Yosan?",
        never_asks="Yosan tidak pernah meminta kode ini lewat chat, telepon, atau email. "
        "Jangan berikan kepada siapa pun.",
    ),
    "en": CodeEmailWords(
        subject="Your Yosan sign-in code: {code}",
        headline="Your Yosan sign-in code",
        highlight="sign-in code",
        note="It works for **{minutes} minutes**, **once**. Type it on the page that asked for it.",
        ignore="Didn't ask for a code? You can ignore this email.",
        not_asked="Didn't ask for a code?",
        report_link="Report it",
        about="Yosan is a helper for your money records, on Telegram and the web.",
        about_link="What is Yosan?",
        never_asks="Yosan never asks for this code in a chat, a call or an email. "
        "Don't share it with anyone.",
    ),
    "ja": CodeEmailWords(
        subject="Yosan のサインインコード: {code}",
        headline="Yosan のサインインコード",
        highlight="サインインコード",
        note="**{minutes} 分間**、**1 回だけ**使えます。コードを求めたページに入力してください。",
        ignore="心当たりがない場合は、このメールは無視してください。",
        not_asked="心当たりがありませんか？",
        report_link="報告する",
        about="Yosan は、Telegram とウェブで使える、お金の記録のためのアシスタントです。",
        about_link="Yosan とは？",
        never_asks="Yosan がチャット・電話・メールでこのコードを尋ねることはありません。"
        "誰にも教えないでください。",
    ),
}


def plain(marked: str) -> str:
    """`marked` without its **bold** stars, for the plain-text part."""
    return BOLD.sub(r"\1", marked)


def about_url(web_url: str) -> str:
    """The web app's "What is Yosan" page, from AVA_WEB_URL."""
    return f"{web_url.rstrip('/')}{ABOUT_PATH}"


def report_url(web_url: str, token: str) -> str:
    """The report page with `token` after the #, where no server log or Referer sees it."""
    return f"{web_url.rstrip('/')}{REPORT_PATH}#{token}"


def stray_line(words: CodeEmailWords, report_page: str | None) -> str:
    """The plain text's line for someone who didn't ask: the report link, or, while reports
    are off, that they can ignore the email."""
    if report_page is None:
        return words.ignore
    return f"{words.not_asked} {words.report_link}: {report_page}"


def code_email_parts(email: CodeEmail, web_url: str) -> CodeEmailParts:
    """The subject, the plain text and the pieces of the HTML for `email`, in its language;
    `web_url` is the web app's address, for the footer's link."""
    language = email.language if email.language in CODE_EMAILS else DEFAULT_LANGUAGE
    words = CODE_EMAILS[language]
    note = words.note.format(minutes=email.minutes)
    about_page = about_url(web_url)
    report_page = None if email.report_token is None else report_url(web_url, email.report_token)
    text = "\n\n".join(
        [
            f"{words.headline}: {email.code}",
            plain(note),
            stray_line(words, report_page),
            SIGN_OFF,
            "--",
            f"{words.about} {words.about_link} {about_page}\n{words.never_asks}",
        ]
    )
    return CodeEmailParts(
        language=language,
        theme=email.theme,
        subject=words.subject.format(code=email.code),
        headline=words.headline,
        highlight=words.highlight,
        code=email.code,
        note=note,
        ignore=words.ignore,
        not_asked=words.not_asked,
        report_link=words.report_link,
        report_url=report_page,
        about=words.about,
        about_link=words.about_link,
        about_url=about_page,
        never_asks=words.never_asks,
        text=text,
    )
