"""A switch someone turned off stays off after a restore (rule 9; D49: each opt-in is its own).

Switching assets, the sheet or its Catatan tabs off records an "off" choice. Restoring an
older backup brings back the "on" from before it, so Yosan would read holdings again or
write to a sheet the person stopped. Each "off" goes on the deletion list as
`choice:<feature>:<user id>:<when>` (deletion/restore_list.py), and `ava deletions-reapply`
switches off again anyone whose restored newest choice for that feature is an "on" from
before that time. Each is switched off as the live switch does it, minus the Google call
(the reapply runs with no sheet client):
- the sheet: its connection, queue row and codes go, and the Catatan tabs end with it;
- Catatan: the entries' last write is forgotten, so switching on again rewrites them;
- assets: the sheet goes too, which needs assets on (D57).
"""

import uuid
from datetime import datetime
from typing import Final

from sqlalchemy import delete, select, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import feature_choices
from ava.content.sheet_tables import sheet_connections, sheet_link_codes, sheet_updates
from ava.metadata.vocabulary import Feature

# The sheet and its Catatan tabs (sheet 2.1): switching the sheet off ends both.
SHEET_FEATURES: Final = (Feature.GOOGLE_SHEET, Feature.GOOGLE_SHEET_ENTRIES)
SHEET_TABLES: Final = (sheet_connections, sheet_updates, sheet_link_codes)

type ChoiceOff = tuple[Feature, uuid.UUID, datetime]


async def choice_offs(connection: AsyncConnection) -> list[ChoiceOff]:
    """Every time someone switched any feature off, for the deletion list."""
    rows = await connection.execute(
        select(feature_choices.c.feature, feature_choices.c.user_id, feature_choices.c.chosen_at)
        .where(feature_choices.c.is_on.is_(False))
    )  # fmt: skip
    return [(Feature(feature), user_id, chosen_at) for feature, user_id, chosen_at in rows.all()]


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


async def is_switched_on_again(connection: AsyncConnection, off: ChoiceOff) -> bool:
    """True when the restored database's newest choice for the feature is an "on" from
    before the person switched it off: the backup predates the off."""
    feature, user_id, off_at = off
    newest = await _newest(connection, user_id, feature)
    return newest is not None and bool(newest["is_on"]) and newest["chosen_at"] <= off_at


async def _record_off_again(
    connection: AsyncConnection, user_id: uuid.UUID, feature: Feature, off_at: datetime
) -> None:
    """An "off" at the original time, when the newest choice is an "on". It takes the
    channel and notice version of the "on" it overrides: the list keeps only who and when."""
    newest = await _newest(connection, user_id, feature)
    if newest is None or not newest["is_on"]:
        return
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


async def _end_sheet(connection: AsyncConnection, user_id: uuid.UUID, off_at: datetime) -> None:
    for table in SHEET_TABLES:
        await connection.execute(delete(table).where(table.c.user_id == user_id))
    for feature in SHEET_FEATURES:
        await _record_off_again(connection, user_id, feature, off_at)


async def _end_entries(connection: AsyncConnection, user_id: uuid.UUID, off_at: datetime) -> None:
    await connection.execute(
        update(sheet_connections)
        .where(sheet_connections.c.user_id == user_id)
        .values(entries_written_hash=None)
    )
    await _record_off_again(connection, user_id, Feature.GOOGLE_SHEET_ENTRIES, off_at)


async def switch_off_again(connection: AsyncConnection, off: ChoiceOff) -> None:
    """The feature switched off again at the original time, with what its switch ends."""
    feature, user_id, off_at = off
    if feature == Feature.GOOGLE_SHEET_ENTRIES:
        await _end_entries(connection, user_id, off_at)
        return
    if feature == Feature.ASSETS:
        await _record_off_again(connection, user_id, Feature.ASSETS, off_at)
    await _end_sheet(connection, user_id, off_at)
