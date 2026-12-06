"""Making a deletion survive a restore (D38, rule 9, after the tracker's
`tracker/ledger/deletions.py` on main).

The metadata `deletions` table lists every owner Ava deleted, but it lives in the
database: restoring an older backup brings back both the owner's rows and a list that
never heard of their deletion. So the ids are also copied to a file the backups don't
touch, and from there to the backup bucket (ops/backup/export_deletions.sh), since losing
the server is the likeliest reason to restore. After any restore, `ava deletions-reapply`
deletes again everyone on the list. The file holds owner kinds and ids, nothing else.

A deletion made after the last copy and before a restore is the one gap: copy often.
"""

import os
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import businesses, users
from ava.deletion import delete_owner_now
from ava.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind

LIST_FILE_MODE: Final = 0o640  # the owner account copies it off through the folder's group
LINE = re.compile(
    r"^(user|business):([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)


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
        if LINE.match(entry) is None:
            raise DeletionListError(f"{path} line {number} isn't an owner: fix or remove it")
        lines.add(entry)
    return lines


def read_deleted(path: Path) -> list[Owner]:
    """The listed owners, sorted, each once; none when there's no list yet."""
    owners: list[Owner] = []
    for entry in sorted(_listed_lines(path)):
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


async def export_deleted(owner_engine: AsyncEngine, path: Path) -> int:
    """Adds the database's deleted owners to the file, keeping any already there."""
    async with owner_engine.connect() as connection:
        rows = await connection.execute(select(deletions.c.owner_kind, deletions.c.owner_id))
        in_database = {f"{kind}:{owner_id}" for kind, owner_id in rows.all()}
    lines = _listed_lines(path) | in_database
    _write(path, lines)
    return len(lines)


@dataclass(frozen=True)
class Reapplied:
    listed: int
    deleted_again: int


async def _was_restored(connection: AsyncConnection, owner: Owner) -> bool:
    """True when the owner is back: their user or business row exists, or the database
    has no record of deleting them (a backup from before)."""
    if owner.kind == OwnerKind.USER:
        principal = exists().where(users.c.user_id == owner.owner_id)
    else:
        principal = exists().where(businesses.c.business_id == owner.owner_id)
    if await connection.scalar(select(principal)):
        return True
    recorded = exists().where(
        deletions.c.owner_kind == owner.kind, deletions.c.owner_id == owner.owner_id
    )
    return not await connection.scalar(select(recorded))


async def reapply_deleted(owner_engine: AsyncEngine, path: Path, files: FileStore) -> Reapplied:
    """After a restore: deletes again every listed owner the restore brought back. Each one
    is recorded as deleted today, so that day's `purge-deletions` may find its cap used."""
    owners = read_deleted(path)
    again = 0
    for owner in owners:
        async with owner_engine.connect() as connection:
            if not await _was_restored(connection, owner):
                continue
        await delete_owner_now(owner_engine, owner, datetime.now(UTC), files)
        again += 1
    return Reapplied(len(owners), again)
