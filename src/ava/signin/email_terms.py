"""The email clause, an opt-in notice accepted when an existing account adds an email (D92).

An email brings a new kind of data (the address, and a password hash if one is set), which
D49 says needs acceptance. People who never add one aren't asked: the clause is accepted,
like WhatsApp's (src/ava/whatsapp/terms.py), on the Account page before the code is sent,
and recorded as a `feature_choices` row (feature "email", the notice version, channel
"web", the time) in the transaction that saves the verified address. Its text is a section
of the agreement (v11 now); the page shows its summary. A new version of the clause is a new number
here, and the page asks for it again the next time someone adds or changes an email.
A web sign-up (D94) accepts the whole agreement, clause included, so it is recorded with the
account it opens (ava/signin/email_signup.py).
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.database.owner_scope import owner_for, scope_to
from ava.feature_choice import Choice, save_choice
from ava.metadata.vocabulary import AgreementChannel, Feature

# 2 from agreement v8 (D100): the clause names the welcome email and Cloudflare Turnstile.
# 3 from v11 (D139): the address is also used for payment news and the plan's reminders.
NOTICE_VERSION: Final = 3


async def accept_email_terms(
    connection: AsyncConnection, user_id: uuid.UUID, notice_version: int, now: datetime
) -> None:
    """Records that this person accepted the email clause, in the version they were shown."""
    await scope_to(connection, owner_for(user_id, None), user_id)
    choice = Choice(Feature.EMAIL, True, notice_version, AgreementChannel.WEB)
    await save_choice(connection, user_id, choice, now)
