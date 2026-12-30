"""The email Yosan's messages and web pages give people who need help: AVA_OPERATOR_CONTACT,
the contact the agreement names (D35), when it is an email address.

The bot, WhatsApp and the web read the same line of .env as Ava, each through SupportEmail
in its own settings, as they read REPORTS_ON. A contact that is no email (blank, CHANGE_ME, a
phone number or a Telegram handle) counts as not set, because the words say "email": every
line that names it is then left out.
"""

from typing import Annotated

from pydantic import BeforeValidator

from ava.signin.email_address import checked_email


def read_support_email(value: object) -> str | None:
    """The address as typed; None when it isn't one."""
    return checked_email(value) if isinstance(value, str) else None


type SupportEmail = Annotated[str | None, BeforeValidator(read_support_email)]
