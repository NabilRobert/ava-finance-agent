"""How a sign-in code reaches an inbox (D74): one small interface, and a fake for tests.

The real sender is `resend_sender.py: ResendSender` (D86), made only when RESEND_API_KEY
and AVA_EMAIL_FROM are both set. Until then Ava has no sender, `AvaState.email_sender` is
None, and asking for a code answers 503 with what to set up, rather than pretending a code
was sent. A sender raises SendingRefused only when the email surely didn't go (Resend's
rate limit or quota, or no connection); Ava then takes the code back and the person is
told to try later or use Telegram. When it can't tell, it returns as if sent. Nothing
retries.

The fake is never chosen by a setting, so no production file can turn it on: tests hand it
to the app themselves (`tests/support/ava_client.py`). It only remembers what it was asked to send.
"""

from dataclasses import dataclass, field
from typing import Protocol

from ava.content.sheet_tables import SheetTheme


@dataclass(frozen=True)
class CodeEmail:
    """One sign-in code email, as the sender is asked to send it."""

    to: str  # the address as the person typed it
    code: str
    minutes: int  # how long the code works, said in the email
    language: str  # "id", "en" or "ja", the page's language when the code was asked for
    theme: SheetTheme  # the web theme ("style") the page showed then: the email's look (D96)
    # The one-time token of its "Report it" link, never the code (D97); None while reports
    # are off, and the email says it can be ignored instead.
    report_token: str | None


class SendingRefused(Exception):
    """The provider won't send right now (its rate limit or daily quota)."""


class EmailSender(Protocol):
    async def send_code(self, email: CodeEmail) -> None: ...


@dataclass
class FakeEmailSender:
    sent: list[CodeEmail] = field(default_factory=list[CodeEmail])
    is_refusing: bool = False  # as Resend does once the day's quota is spent

    async def send_code(self, email: CodeEmail) -> None:
        if self.is_refusing:
            raise SendingRefused
        self.sent.append(email)

    def last_code_to(self, address: str) -> str:
        """The latest code sent to `address`, as a test reads it from the inbox."""
        for email in reversed(self.sent):
            if email.to == address:
                return email.code
        raise LookupError(f"no code was sent to {address}")
