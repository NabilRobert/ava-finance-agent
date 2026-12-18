"""A sheet someone switched off stays off after a restore (design, section 4; rule 9).

Switching the sheet off deletes the connection and records an "off" choice. Restoring an
older backup brings back both the connection and an "on" choice, so Yosan would start
writing to a sheet the person disconnected. Each "off" goes on the deletion list as
`sheet:<user id>:<when>` (deletion_list.py), and `ava deletions-reapply` switches off
again anyone whose restored newest choice is an "on" from before that time.
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy import delete, select
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections, sheet_link_codes, sheet_updates
from ava.metadata.vocabulary import Feature

# The sheet and its Catatan tabs (sheet 2.1): switching the sheet off ends both.
SHEET_FEATURES: Final = (Feature.GOOGLE_SHEET, Feature.GOOGLE_SHEET_ENTRIES)
SHEET_TABLES: Final = (sheet_connections, sheet_updates, sheet_link_codes)


async def sheet_offs(connection: AsyncConnection) -> list[tuple[uuid.UUID, datetime]]:
    """Every time someone switched the sheet off, for the deletion list."""
    rows = await connection.execute(
        select(feature_choices.c.user_id, feature_choices.c.chosen_at).where(
            feature_choices.c.feature == Feature.GOOGLE_SHEET, feature_choices.c.is_on.is_(False)
        )
    )
    return [(user_id, chosen_at) for user_id, chosen_at in rows.all()]


async def _newest(
    connection: AsyncConnection, user_id: uuid.UUID, feature: Feature
) -> RowMapping | None:
    found = await connection.execute(
        select(feature_choices)
        .where(feature_choices.c.user_id == user_id, feature_choices.c.feature == feature)
        .order_by(feature_choices.c.chosen_at.desc())
        .limit(1)
    )
    return found.mappings().first()


async def is_switched_on_again(
    connection: AsyncConnection, user_id: uuid.UUID, off_at: datetime
) -> bool:
    """True when the restored database's newest sheet choice is an "on" from before the
    person switched off: the backup predates the off."""
    newest = await _newest(connection, user_id, Feature.GOOGLE_SHEET)
    return newest is not None and bool(newest["is_on"]) and newest["chosen_at"] <= off_at


async def switch_off_again(
    connection: AsyncConnection, user_id: uuid.UUID, off_at: datetime
) -> None:
    """Deletes the restored connection, its queue row and codes, and records "off" again
    at the original time. The off row takes the channel and notice version of the "on"
    it overrides: the list keeps only who and when."""
    for table in SHEET_TABLES:
        await connection.execute(delete(table).where(table.c.user_id == user_id))
    for feature in SHEET_FEATURES:
        newest = await _newest(connection, user_id, feature)
        if newest is None or not newest["is_on"]:
            continue
        await connection.execute(
            feature_choices.insert().values(
                choice_id=uuid.uuid4(),
                user_id=user_id,
                feature=feature,
                is_on=False,
                notice_version=newest["notice_version"],
                channel=newest["channel"],
                chosen_at=off_at,
            )
        )
