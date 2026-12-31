"""How Yosan's emails reach an inbox (D74): one small interface, and a fake for tests.

Three kinds: a sign-in code (D86, D96), the one welcome email after a web sign-up opens
an account (D99), and a plan's emails: that it is ending, or that a payment was approved
(D138, sent by ava/plans/plan_emails.py).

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
from datetime import date
from typing import Literal, Protocol

from ava.agreement import Language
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


@dataclass(frozen=True)
class WelcomeEmail:
    """The welcome email after a web sign-up opened an account (D99)."""

    to: str  # the address the code proved
    language: Language  # the page's language at sign-up, as the account keeps it
    theme: SheetTheme  # the web theme the page showed when the agreement was accepted
    is_whatsapp_on: bool  # Yosan has a WhatsApp number, so the email names it too


# A plan email's kinds: the reminders (ava/plans/reminder_kinds.py) and "approved".
type PlanEmailKind = Literal[
    "ends_soon",
    "last_day",
    "extra_day",
    "last_extra_day",
    "before_deletion",
    "plan_started",
    "active_again",
    "approved",
]


@dataclass(frozen=True)
class PlanEmailDays:
    """The days a reminder's words name (D160)."""

    ends_on: date  # the plan's last day
    frozen_on: date  # the first day frozen for not paying, after the extra days
    # The day the account and its data are deleted; None only for a kind that doesn't name it.
    deleted_on: date | None
    first_day: date | None = None  # of the paid period ending then; None for a free month


@dataclass(frozen=True)
class PlanEmail:
    """One plan email. Never a code or bank details: the Paket page has them."""

    to: str  # the account's email
    language: Language  # the person's kept language
    kind: PlanEmailKind
    days: PlanEmailDays | None  # None for approved, whose words name no day
    # Their free month was used before, so they begin in the extra days (D160): "extra_day"
    # says why. From the reminder (plans/reminder_reads.py: is_free_month_used).
    is_free_month_used: bool = False


class SendingRefused(Exception):
    """The provider won't send right now (its rate limit or daily quota)."""


class EmailSender(Protocol):
    async def send_code(self, email: CodeEmail) -> None: ...

    async def send_welcome(self, email: WelcomeEmail) -> None: ...

    async def send_plan(self, email: PlanEmail) -> bool:
        """False: it may or may not arrive, so nothing may count on it."""
        ...


@dataclass
class FakeEmailSender:
    sent: list[CodeEmail] = field(default_factory=list[CodeEmail])
    welcomed: list[WelcomeEmail] = field(default_factory=list[WelcomeEmail])
    planned: list[PlanEmail] = field(default_factory=list[PlanEmail])
    is_refusing: bool = False  # as Resend does once the day's quota is spent
    is_unsure: bool = False  # as when Resend never answers: a plan email may arrive

    async def send_code(self, email: CodeEmail) -> None:
        if self.is_refusing:
            raise SendingRefused
        self.sent.append(email)

    async def send_welcome(self, email: WelcomeEmail) -> None:
        if self.is_refusing:
            raise SendingRefused
        self.welcomed.append(email)

    async def send_plan(self, email: PlanEmail) -> bool:
        if self.is_refusing:
            raise SendingRefused
        self.planned.append(email)
        return not self.is_unsure

    def last_code_to(self, address: str) -> str:
        """The latest code sent to `address`, as a test reads it from the inbox."""
        for email in reversed(self.sent):
            if email.to == address:
                return email.code
        raise LookupError(f"no code was sent to {address}")
