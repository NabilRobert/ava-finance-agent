"""How a sign-in code reaches an inbox (D74): one small interface, and a fake for tests.

The real sender is Resend's free plan, from a Yosan domain still to be added; its address
goes in settings. Until that domain exists Ava has no sender, `AvaState.email_sender` is
None, and asking for a code answers 503 with what to set up, rather than pretending a code
was sent. The plan's small daily quota is shared with other sites: when Resend refuses
(its rate limit or quota), a sender raises SendingRefused, and the person is told to try
later or use Telegram. Nothing retries in a loop.

The fake is never chosen by a setting, so no production file can turn it on: tests hand it
to the app themselves (`tests/ava_client.py`). It only remembers what it was asked to send.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class CodeEmail:
    to: str  # the address as the person typed it
    code: str
    minutes: int  # how long the code works, said in the email
    language: str  # "id", "en" or "ja", the page's language when the code was asked for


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
