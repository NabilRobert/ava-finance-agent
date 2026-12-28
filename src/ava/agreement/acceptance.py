"""Recording that a person accepted the agreement, and asking whether they have (D35).

People who came through Telegram, the web or WhatsApp's chat are asked, each
acceptance noting its channel. Owners made another way (the synthetic world, tests)
are made-up data, not people who could consent.
"""

import uuid
from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql.elements import ColumnElement

from ava.agreement import NAMES_SHOWN_FROM_VERSION, REQUIRED_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.metadata.vocabulary import AgreementChannel


def accepted_required_version(user_id: object) -> ColumnElement[bool]:
    """True when this user accepted the newest version that needs it, or a later one."""
    return exists().where(
        agreement_acceptances.c.user_id == user_id,
        agreement_acceptances.c.version >= REQUIRED_VERSION,
    )


def accepted_any_version(user_id: object) -> ColumnElement[bool]:
    """True when this user ever accepted one: a real person, asked by some channel."""
    return exists().where(agreement_acceptances.c.user_id == user_id)


def agreed_names_shown(user_id: object) -> ColumnElement[bool]:
    """True when this user accepted a version whose privacy notice lets the operator see
    their Telegram name and @username (D48)."""
    return exists().where(
        agreement_acceptances.c.user_id == user_id,
        agreement_acceptances.c.version >= NAMES_SHOWN_FROM_VERSION,
    )


async def has_accepted(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    return bool(await connection.scalar(select(accepted_required_version(user_id))))


async def record_acceptance(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    version: int,
    channel: AgreementChannel,
    now: datetime,
) -> None:
    """Keeps the first acceptance of a version; accepting it again changes nothing."""
    await connection.execute(
        insert(agreement_acceptances)
        .values(user_id=user_id, version=version, channel=channel, accepted_at=now)
        .on_conflict_do_nothing(index_elements=["user_id", "version"])
    )
