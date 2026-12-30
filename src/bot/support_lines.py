"""The lines that give Yosan's support email, the same on Telegram and WhatsApp.

They end help, the thanks for a report and, on WhatsApp alone (D140), a payment's proof
received or turned down. No other reply carries one, and Yosan never writes first to say it.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class SupportLines:
    """Each takes {email}."""

    help: str
    report: str
    payment: str


SUPPORT_LINES: Final[dict[Language, SupportLines]] = {
    "id": SupportLines(
        help="Butuh bantuan lain? Email {email}",
        report="Perlu jawaban lewat email? Tulis ke {email}",
        payment="Butuh bantuan? Email {email}",
    ),
    "en": SupportLines(
        help="Need other help? Email {email}",
        report="Need an answer by email? Write to {email}",
        payment="Need help? Email {email}",
    ),
    # Japanese is off (D154): the English words until it is offered again.
    "ja": SupportLines(
        help="Need other help? Email {email}",
        report="Need an answer by email? Write to {email}",
        payment="Need help? Email {email}",
    ),
}


def help_line(language: Language, email: str | None) -> str | None:
    """Help's last line; None when no support email is set."""
    return None if email is None else SUPPORT_LINES[language].help.format(email=email)


def with_support(text: str, line: str, email: str | None) -> str:
    """`text` with `line` under it; `text` alone when no support email is set."""
    return text if email is None else f"{text}\n{line.format(email=email)}"
