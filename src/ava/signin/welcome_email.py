"""The one welcome email after a web sign-up opens an account (D99), in id, en and ja.

It goes once, when accepting the agreement opens the account (`api/email_signup.py`), and
says the one thing left: connect a chat within the days an unconnected account is kept
(`ava/deletion/unconnected.py`), or the account and its email are deleted. WhatsApp is
named only while Yosan has a WhatsApp number, the rule the web uses for its WhatsApp row.

It looks like the code email (D96): the page's theme and language, the same frame and
footer (`email_html.py`), and the footer's "What is Yosan?" words. It holds no code, no
report link and nothing that tracks; its one other link is the web app itself, as plain
small text rather than a button. Its "never asks" line speaks of sign-in codes in
general, since this email carries none.

`**two stars**` make words bold in the HTML; the plain text drops them (`email_words.py`).
"""

from dataclasses import dataclass

from ava.agreement import Language
from ava.content.sheet_tables import SheetTheme
from ava.deletion.unconnected import UNCONNECTED_LIFETIME
from ava.signin.email_sender import WelcomeEmail
from ava.signin.email_words import CODE_EMAILS, SIGN_OFF, about_url, plain


@dataclass(frozen=True)
class WelcomeEmailWords:
    subject: str
    headline: str
    highlight: str  # the phrase of `headline` shown on a highlight, as in the code email
    step: str  # the step left; with {chats} and {days}, and **bold**
    telegram: str  # {chats} while WhatsApp is off
    telegram_or_whatsapp: str  # {chats} while it's on
    open_link: str  # the words of the link to the web app
    never_asks: str  # the footer: Yosan never asks for a sign-in code


@dataclass(frozen=True)
class WelcomeEmailParts:
    language: Language
    theme: SheetTheme
    subject: str
    headline: str
    highlight: str
    step: str  # still marked with **bold**
    open_link: str
    web_url: str
    about: str
    about_link: str
    about_url: str
    never_asks: str
    text: str  # the whole plain-text body


# One entry per `Language` the page can sign up in: the body only accepts those, so there is
# no fallback (test_welcome_email_html.py checks that none is missing).
WELCOME_EMAILS: dict[Language, WelcomeEmailWords] = {
    "id": WelcomeEmailWords(
        subject="Selamat datang di Yosan",
        headline="Selamat datang di Yosan",
        highlight="Selamat datang",
        step="Tinggal satu langkah: hubungkan **{chats}** dalam **{days} hari**. "
        "Jika tidak, akun dan email-mu akan dihapus.",
        telegram="Telegram",
        telegram_or_whatsapp="Telegram atau WhatsApp",
        open_link="Buka Yosan",
        never_asks="Yosan tidak pernah meminta kode masuk lewat chat, telepon, atau email. "
        "Jangan berikan kepada siapa pun.",
    ),
    "en": WelcomeEmailWords(
        subject="Welcome to Yosan",
        headline="Welcome to Yosan",
        highlight="Welcome",
        step="One step left: connect **{chats}** within **{days} days**. "
        "If you don't, your account and its email are deleted.",
        telegram="Telegram",
        telegram_or_whatsapp="Telegram or WhatsApp",
        open_link="Open Yosan",
        never_asks="Yosan never asks for a sign-in code in a chat, a call or an email. "
        "Don't share one with anyone.",
    ),
    "ja": WelcomeEmailWords(
        subject="Yosan へようこそ",
        headline="Yosan へようこそ",
        highlight="ようこそ",
        step="あと 1 ステップです。**{days} 日以内**に **{chats}** を接続してください。"
        "接続しないと、アカウントとメールアドレスは削除されます。",
        telegram="Telegram",
        telegram_or_whatsapp="Telegram または WhatsApp",
        open_link="Yosan を開く",
        never_asks="Yosan がチャット・電話・メールでサインインコードを尋ねることはありません。"
        "誰にも教えないでください。",
    ),
}


def _step(words: WelcomeEmailWords, is_whatsapp_on: bool) -> str:
    """The step left, naming the chats a new account can connect today."""
    chats = words.telegram_or_whatsapp if is_whatsapp_on else words.telegram
    return words.step.format(chats=chats, days=UNCONNECTED_LIFETIME.days)


def welcome_email_parts(email: WelcomeEmail, web_url: str) -> WelcomeEmailParts:
    """The subject, the plain text and the pieces of the HTML for `email`, in its language;
    `web_url` is the web app's address, for its link and the footer's."""
    words = WELCOME_EMAILS[email.language]
    footer = CODE_EMAILS[email.language]  # the code email's footer words: one footer for both
    step = _step(words, email.is_whatsapp_on)
    about_page = about_url(web_url)
    text = "\n\n".join(
        [
            words.headline,
            plain(step),
            f"{words.open_link}: {web_url}",
            SIGN_OFF,
            "--",
            f"{footer.about} {footer.about_link} {about_page}\n{words.never_asks}",
        ]
    )
    return WelcomeEmailParts(
        language=email.language,
        theme=email.theme,
        subject=words.subject,
        headline=words.headline,
        highlight=words.highlight,
        step=step,
        open_link=words.open_link,
        web_url=web_url,
        about=footer.about,
        about_link=footer.about_link,
        about_url=about_page,
        never_asks=words.never_asks,
        text=text,
    )
