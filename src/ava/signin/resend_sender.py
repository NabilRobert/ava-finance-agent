"""The real email sender: one POST to Resend's email API per email (D86).

Each email has a plain-text part and an HTML part, with the logo inside it as an inline
attachment (D96: `email_words.py` and `email_html.py`). The welcome email (D99:
`welcome_email.py`) goes the same way, and ends the same three ways; Ava only logs a
refused one, since the account is open by then.

Resend's free plan sends 100 emails a day and 3,000 a month, shared with the account's other
domains, so it will sometimes refuse. Each send ends in one of three ways, and Ava
(`api/email.py`) acts on them:

- sent: Resend took the email (2xx);
- refused: definitely not sent. Resend said no (any 4xx: its rate limit, the day's quota, or
  a bad key or from-address, which is logged as an error to fix), or the connection never
  opened. `SendingRefused` is raised and Ava takes the code back;
- unsure: the request went but no clear answer came back (a timeout while waiting, a 5xx).
  The email may have arrived, so the code is kept and the page goes on as if it was sent;
  the person can ask for another after the code page's wait. Nothing raises, so no 500.

Nothing retries: a retry after an unsure send could deliver twice and spend a quota that
is small already. The timeout is short because the person is waiting on the page. The
address and the code are never logged; only Resend's error name (`daily_quota_exceeded`).
"""

import logging
from dataclasses import dataclass
from typing import TypedDict, cast

import httpx

from ava.plans.plan_email_words import plan_email_parts
from ava.settings import AvaSettings
from ava.signin.email_html import (
    ResendAttachment,
    code_email_html,
    logo_attachment,
    welcome_email_html,
)
from ava.signin.email_sender import CodeEmail, PlanEmail, SendingRefused, WelcomeEmail
from ava.signin.email_words import code_email_parts
from ava.signin.welcome_email import welcome_email_parts

RESEND_EMAILS_URL = "https://api.resend.com/emails"
# Seconds: connecting should take well under a second; Resend usually answers in under one.
SEND_TIMEOUT = httpx.Timeout(5.0, connect=3.0)

log = logging.getLogger(__name__)


class ResendEmail(TypedDict):
    """The body of a POST to Resend's /emails."""

    to: list[str]
    subject: str
    text: str
    html: str
    attachments: list[ResendAttachment]


def resend_email(email: CodeEmail, web_url: str) -> ResendEmail:
    """What Resend is asked to send for `email`, without the from-address."""
    parts = code_email_parts(email, web_url)
    return ResendEmail(
        to=[email.to],
        subject=parts.subject,
        text=parts.text,
        html=code_email_html(parts),
        attachments=[logo_attachment(parts.theme)],
    )


def resend_welcome(email: WelcomeEmail, web_url: str) -> ResendEmail:
    """What Resend is asked to send for the welcome email, without the from-address."""
    parts = welcome_email_parts(email, web_url)
    return ResendEmail(
        to=[email.to],
        subject=parts.subject,
        text=parts.text,
        html=welcome_email_html(parts),
        attachments=[logo_attachment(parts.theme)],
    )


def resend_plan(email: PlanEmail, web_url: str) -> ResendEmail:
    """What Resend is asked to send for a plan email (D138), without the from-address."""
    parts = plan_email_parts(email, web_url)
    return ResendEmail(
        to=[email.to],
        subject=parts.subject,
        text=parts.text,
        html=welcome_email_html(parts),
        attachments=[logo_attachment(parts.theme)],
    )


@dataclass(frozen=True)
class ResendSender:
    api_key: str
    from_address: str
    web_url: str  # AVA_WEB_URL, for the emails' links
    transport: httpx.AsyncBaseTransport | None = None  # tests pass an httpx.MockTransport

    async def send_code(self, email: CodeEmail) -> None:
        await self._send(resend_email(email, self.web_url))

    async def send_welcome(self, email: WelcomeEmail) -> None:
        await self._send(resend_welcome(email, self.web_url))

    async def send_plan(self, email: PlanEmail) -> bool:
        return await self._send(resend_plan(email, self.web_url))

    async def _send(self, email: ResendEmail) -> bool:
        """One POST: True once Resend took it, False when it may have; raises SendingRefused
        when the email surely didn't go."""
        # "from" is a Python keyword, so it can't be a TypedDict field; it's added here.
        payload = {"from": self.from_address, **email}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=SEND_TIMEOUT, transport=self.transport) as http:
                response = await http.post(RESEND_EMAILS_URL, json=payload, headers=headers)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            log.warning("Resend unreachable, so no email was sent (%s)", type(error).__name__)
            raise SendingRefused from error
        except httpx.HTTPError as error:
            log.warning("Resend didn't answer; the email may arrive (%s)", type(error).__name__)
            return False
        return _is_taken(response)


def _is_taken(response: httpx.Response) -> bool:
    """False when Resend may or may not send it; raises SendingRefused when it said no."""
    if response.is_success:
        return True
    if response.is_client_error:
        if response.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            log.error(
                "Resend refused the key or the from-address (%s): check RESEND_API_KEY and "
                "AVA_EMAIL_FROM, and that the sending domain is verified",
                response.status_code,
            )
        else:
            log.warning("Resend refused an email: %s %s", response.status_code, _name(response))
        raise SendingRefused
    log.warning("Resend answered %s; the email may not arrive", response.status_code)
    return False


def _name(response: httpx.Response) -> str:
    """Resend's error name, such as rate_limit_exceeded; never the message, which may quote."""
    try:
        body: object = response.json()
    except ValueError:
        return "(no JSON)"
    if not isinstance(body, dict):
        return "(no name)"
    name: object = cast(dict[str, object], body).get("name")
    return name if isinstance(name, str) else "(no name)"


def sender_from(settings: AvaSettings) -> ResendSender | None:
    """The sender when both settings are set; None means no sender, and codes answer 503."""
    if settings.resend_api_key is None or settings.email_from is None:
        return None
    return ResendSender(settings.resend_api_key, settings.email_from, settings.web_url)
