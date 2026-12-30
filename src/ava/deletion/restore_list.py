"""Making a deletion survive a restore (D38, rule 9, after the tracker's
`tracker/ledger/deletions.py` on main).

The metadata `deletions` table lists every owner Ava deleted, but it lives in the
database: restoring an older backup brings back both the owner's rows and a list that
never heard of their deletion. So the ids are also copied to a file the backups don't
touch, and from there to the backup bucket (ops/backup/export_deletions.sh), since losing
the server is the likeliest reason to restore. After any restore, `ava deletions-reapply`
shows who on the list came back, and deletes them again once confirmed with `--yes`. That also
starts everyone's wait before a deletion for not paying over, as the backup knows no payment
made since (bug 293), and gives each deletion that waits its full grace again
(after_restore.py).
The file holds owner kinds and ids, nothing else. Deleting someone's holdings but not them
(D57) adds a `holdings:<user id>:<when>` line: a restore brings back holdings made before
that time, which `deletions-reapply` deletes again; ones added since stay. Switching an
opt-in off (assets, the Google Sheet, its Catatan tabs) adds a
`choice:<feature>:<user id>:<when>` line: a restored "on" from before then is switched off
again (src/ava/sheet/restore.py). Lists from before Catatan and assets were covered hold
`sheet:<user id>:<when>` lines, still read as the sheet's.

A deletion made after the last copy and before a restore is the one gap: copy often.
"""

import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import ColumnElement, Exists, Table, delete, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import (
    custom_holding_kinds,
    holding_deletions,
    holding_drafts,
    holdings,
    kind_liquidity,
)
from ava.content.tables import businesses, pending_deletions, users
from ava.deletion.owners import DeletionLists, delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import Feature, OwnerKind
from ava.plans.everyones_wait import start_everyones_wait_over
from ava.sheet.restore import ChoiceOff, choice_offs, is_switched_on_again, switch_off_again

LIST_FILE_MODE: Final = 0o640  # the owner account copies it off through the folder's group
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
LINE = re.compile(rf"^(user|business):({_UUID})$")
_WHEN = r"(\d{4}-\d\d-\d\dT[0-9:.]+\+00:00)"
HOLDINGS_LINE = re.compile(rf"^holdings:({_UUID}):{_WHEN}$")
SHEET_LINE = re.compile(rf"^sheet:({_UUID}):{_WHEN}$")  # before choice: lines, the sheet's
_FEATURES = "|".join(feature.value for feature in Feature)
CHOICE_LINE = re.compile(rf"^choice:({_FEATURES}):({_UUID}):{_WHEN}$")


class DeletionListError(Exception):
    """The list file has a line that isn't an owner."""


def _listed_lines(path: Path) -> set[str]:
    if not path.exists():
        return set()
    lines: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        entry = line.strip()
        if not entry:
            continue
        if not any(
            pattern.match(entry) for pattern in (LINE, HOLDINGS_LINE, SHEET_LINE, CHOICE_LINE)
        ):
            raise DeletionListError(f"{path} line {number} isn't an owner: fix or remove it")
        lines.add(entry)
    return lines


def read_deleted(path: Path) -> list[Owner]:
    """The listed owners, sorted, each once; none when there's no list yet."""
    owners: list[Owner] = []
    for entry in sorted(line for line in _listed_lines(path) if LINE.match(line)):
        kind, owner_id = entry.split(":", 1)
        owners.append(Owner(kind=OwnerKind(kind), owner_id=uuid.UUID(owner_id)))
    return owners


def _write(path: Path, lines: set[str]) -> None:
    """Writes atomically, so a crash can't leave half a list."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, LIST_FILE_MODE)
    os.fchmod(descriptor, LIST_FILE_MODE)  # whatever the umask or a leftover's mode
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.writelines(f"{line}\n" for line in sorted(lines))
    partial.replace(path)


def _dated(path: Path, pattern: re.Pattern[str]) -> list[tuple[uuid.UUID, datetime]]:
    found: list[tuple[uuid.UUID, datetime]] = []
    for entry in sorted(_listed_lines(path)):
        match = pattern.match(entry)
        if match is not None:
            found.append((uuid.UUID(match[1]), datetime.fromisoformat(match[2])))
    return found


def read_holding_deletions(path: Path) -> list[tuple[uuid.UUID, datetime]]:
    """Each person whose holdings were deleted, and when, from the `holdings:` lines."""
    return _dated(path, HOLDINGS_LINE)


def read_choice_offs(path: Path) -> list[ChoiceOff]:
    """Each time someone switched a feature off, from the `choice:` lines and the older
    `sheet:` ones; a sheet off listed both ways counts once."""
    offs = {(Feature.GOOGLE_SHEET, user_id, when) for user_id, when in _dated(path, SHEET_LINE)}
    for line in sorted(_listed_lines(path)):
        found = CHOICE_LINE.match(line)
        if found:
            offs.add((Feature(found[1]), uuid.UUID(found[2]), datetime.fromisoformat(found[3])))
    return sorted(offs)


async def export_deleted(owner_engine: AsyncEngine, path: Path) -> int:
    """Adds the database's deleted owners, deleted holdings and switches turned off to the
    file, keeping any already there."""
    async with owner_engine.connect() as connection:
        rows = await connection.execute(select(deletions.c.owner_kind, deletions.c.owner_id))
        in_database = {f"{kind}:{owner_id}" for kind, owner_id in rows.all()}
        holdings_rows = await connection.execute(
            select(holding_deletions.c.user_id, holding_deletions.c.deleted_at).where(
                holding_deletions.c.deleted_at.is_not(None)
            )
        )
        in_database |= {
            f"holdings:{user_id}:{deleted_at.astimezone(UTC).isoformat()}"
            for user_id, deleted_at in holdings_rows.all()
        }
        in_database |= {
            f"choice:{feature}:{user_id}:{off_at.astimezone(UTC).isoformat()}"
            for feature, user_id, off_at in await choice_offs(connection)
        }
    lines = _listed_lines(path) | in_database
    _write(path, lines)
    return len(lines)


@dataclass(frozen=True)
class ReapplyPlan:
    listed: int
    restored: list[Owner]  # on the list and back after the restore: to delete again
    # Of those, people or businesses alive in the restored database with no deletion
    # pending there. A genuine one whose request came after the backup looks like this;
    # so does an id planted in the list by whoever took over the server. Check first.
    unexpected: list[Owner]
    # People whose holdings were deleted and are back: (person, deleted at) (D57).
    restored_holdings: list[tuple[uuid.UUID, datetime]] = field(
        default_factory=list[tuple[uuid.UUID, datetime]]
    )
    # Switches turned off and on again: (feature, person, switched off at).
    restored_choices: list[ChoiceOff] = field(default_factory=list[ChoiceOff])

    @property
    def is_anything_back(self) -> bool:
        """Someone, someone's deleted holdings, or a switch turned off: what a restore
        must not keep."""
        return bool(self.restored or self.restored_holdings or self.restored_choices)


def _principal_exists(owner: Owner) -> Exists:
    if owner.kind == OwnerKind.USER:
        return exists().where(users.c.user_id == owner.owner_id)
    return exists().where(businesses.c.business_id == owner.owner_id)


async def _was_restored(connection: AsyncConnection, owner: Owner) -> bool:
    """True when the owner is back: their user or business row exists, or the database
    has no record of deleting them (a backup from before)."""
    if await connection.scalar(select(_principal_exists(owner))):
        return True
    recorded = exists().where(
        deletions.c.owner_kind == owner.kind, deletions.c.owner_id == owner.owner_id
    )
    return not await connection.scalar(select(recorded))


async def _is_unexpected(connection: AsyncConnection, owner: Owner) -> bool:
    pending = exists().where(
        pending_deletions.c.owner_kind == owner.kind,
        pending_deletions.c.owner_id == owner.owner_id,
    )
    alive = await connection.scalar(select(_principal_exists(owner)))
    return bool(alive) and not await connection.scalar(select(pending))


async def plan_reapply(owner_engine: AsyncEngine, path: Path) -> ReapplyPlan:
    """After a restore: who on the list came back, deleting nobody yet."""
    owners = read_deleted(path)
    restored: list[Owner] = []
    unexpected: list[Owner] = []
    async with owner_engine.connect() as connection:
        for owner in owners:
            if not await _was_restored(connection, owner):
                continue
            restored.append(owner)
            if await _is_unexpected(connection, owner):
                unexpected.append(owner)
        restored_holdings = [
            (user_id, deleted_at)
            for user_id, deleted_at in read_holding_deletions(path)
            if await _any_made_before(connection, user_id, deleted_at)
        ]
        restored_choices = [
            off for off in read_choice_offs(path) if await is_switched_on_again(connection, off)
        ]
    return ReapplyPlan(len(owners), restored, unexpected, restored_holdings, restored_choices)


async def reapply_deleted(
    owner_engine: AsyncEngine,
    plan: ReapplyPlan,
    files: FileStore,
    lists: DeletionLists | None = None,
) -> int:
    """Deletes again everyone the plan found restored. Each is recorded as deleted today,
    so that day's `purge-deletions` may find its cap used. No cap here: the person running
    it confirmed the plan (`ava deletions-reapply --yes`). A restored blocked person goes
    back on the blocked list (D91), and one whose free month was used back on that list
    (D160): the backup may predate either.

    First everyone's wait before a deletion for not paying starts over, also when nobody came
    back, and even if a deletion here then fails."""
    async with owner_engine.begin() as connection:
        await start_everyones_wait_over(connection, datetime.now(UTC))
    for owner in plan.restored:
        await delete_owner_now(
            owner_engine, owner, datetime.now(UTC), files, lists or DeletionLists()
        )
    for user_id, deleted_at in plan.restored_holdings:  # amounts go with their holdings
        async with owner_engine.begin() as connection:
            for table in HOLDINGS_TABLES:
                await connection.execute(
                    delete(table).where(*_made_before(table, user_id, deleted_at))
                )
    for off in plan.restored_choices:
        async with owner_engine.begin() as connection:
            await switch_off_again(connection, off)
    return len(plan.restored) + len(plan.restored_holdings) + len(plan.restored_choices)


# What a holdings deletion takes (D57, D61, D103), in the order it deletes them: drafts, then
# the holdings, then the person's own kinds, which the holdings link to, then their answers
# for the fixed kinds. A restore can bring back any of them.
HOLDINGS_TABLES: Final[tuple[Table, ...]] = (
    holding_drafts,
    holdings,
    custom_holding_kinds,
    kind_liquidity,
)


async def _any_made_before(
    connection: AsyncConnection, user_id: uuid.UUID, deleted_at: datetime
) -> bool:
    for table in HOLDINGS_TABLES:
        found = await connection.scalar(
            select(exists().where(*_made_before(table, user_id, deleted_at)))
        )
        if found:
            return True
    return False


def _made_before(
    table: Table, user_id: uuid.UUID, deleted_at: datetime
) -> list[ColumnElement[bool]]:
    """A person's rows made before their holdings were deleted: back from a restore."""
    return [table.c.user_id == user_id, table.c.created_at <= deleted_at]
