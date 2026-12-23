"""The sign-in code email, with its "Report it" token (D97), for both code sends: signing in
(`api/email.py`) and Account's add-email (`api/account_email.py`).

A token is saved for each email that goes, just before it goes, in its own transaction,
only while reports are on (D98's REPORTS_ON) and only for an inbox on an account, which
the token names. Any other email carries no link and says it can be ignored, as D96 had
it. Its own module, apart from the report route (`api/code_reports.py`), because that
route leans on the reports routes, which lean on the people routes, which lean on
`api/email.py`.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from ava.api.shared import AvaState
from ava.content.sheet_tables import SheetTheme
from ava.signin.code_reports import save_report_token
from ava.signin.email_address import email_key
from ava.signin.email_codes import email_code_key
from ava.signin.email_sender import CodeEmail


@dataclass(frozen=True)
class CodeToSend:
    """A code on its way: the inbox, the account it is on, the code, and the language and
    theme of the page that asked."""

    address: str
    user_id: uuid.UUID | None  # None: on no account, so the email gets no report link
    code: str
    language: str
    theme: SheetTheme  # the email's look (D96)


async def code_email(state: AvaState, sending: CodeToSend, minutes: int) -> CodeEmail:
    """The code email, with a new report token saved for it while reports are on and the
    inbox is on an account (only account holders can report, D97); with none otherwise."""
    if state.reports is None or sending.user_id is None:
        return _email(sending, minutes, None)
    key = email_code_key(state.keys.master_key)
    async with state.engine.begin() as connection:
        token = await save_report_token(
            connection, key, email_key(sending.address), sending.user_id, datetime.now(UTC)
        )
    return _email(sending, minutes, token)


def _email(sending: CodeToSend, minutes: int, report_token: str | None) -> CodeEmail:
    language, theme = sending.language, sending.theme
    return CodeEmail(sending.address, sending.code, minutes, language, theme, report_token)
