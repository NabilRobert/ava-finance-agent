"""WhatsApp's own clauses, an opt-in notice accepted when someone starts on WhatsApp (D90).

Using WhatsApp brings a new kind of data (the WhatsApp id and the phone number) and a new
carrier (Meta), which D49 says needs acceptance. People on Telegram and the web never give
either, so they aren't asked again: the clauses are accepted, like a feature's notice
(D51), only by someone starting on WhatsApp, when they sign up in the chat or connect an
account. Each acceptance is a `feature_choices` row (feature "whatsapp", the notice version,
channel "whatsapp", the time). Nothing WhatsApp-specific is kept before it: the phone is
written in the same transaction that records the acceptance.

The clauses' text is a draft until the lawyer signs the next agreement version off
(docs/planning/agreement-whatsapp-draft.md); the chat shows their summary
(src/whatsapp/sign_up_lines.py). A new version of the clauses is a new number here, and
everyone connected is shown them again in the chat.
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.feature_choice import Choice, save_choice
from ava.metadata.vocabulary import AgreementChannel, Feature
from ava.owner_scope import owner_for, scope_to
from ava.worth_store import newest_choice

NOTICE_VERSION: Final = 1


async def accept_whatsapp_terms(
    connection: AsyncConnection, user_id: uuid.UUID, notice_version: int, now: datetime
) -> None:
    """Records that this person accepted WhatsApp's clauses, in the version they were shown."""
    await scope_to(connection, owner_for(user_id, None), user_id)
    choice = Choice(Feature.WHATSAPP, True, notice_version, AgreementChannel.WHATSAPP)
    await save_choice(connection, user_id, choice, now)


async def has_current_terms(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether this person accepted the newest version of WhatsApp's clauses."""
    await scope_to(connection, owner_for(user_id, None), user_id)
    newest = await newest_choice(connection, user_id, Feature.WHATSAPP)
    return newest is not None and newest["is_on"] and newest["notice_version"] >= NOTICE_VERSION
