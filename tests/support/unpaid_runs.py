"""The unpaid deletion job on a test's throwaway database, a day at a time (D160)."""

import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import select

from ava.content.tables import users
from ava.deletion.unpaid_job import UnpaidJob, UnpaidRun, UnpaidSwitches, delete_unpaid_accounts
from ava.entries.file_store import FileStore

from ..conftest import Databases
from .unpaid import STARTS_ON, noon


class Runs:
    """The job on this test's database, and what the admin heard."""

    def __init__(self, databases: Databases, files_dir: Path) -> None:
        self.databases = databases
        self.files = FileStore(files_dir)
        self.heard: list[str] = []

    async def on(
        self, day: date, *, is_deletion_on: bool = True, starts_on: date | None = STARTS_ON
    ) -> UnpaidRun:
        switches = UnpaidSwitches(starts_on, is_deletion_on)
        return await delete_unpaid_accounts(
            UnpaidJob(self.databases.owner, noon(day), self.files, switches, self.heard.append)
        )

    async def has(self, user_id: uuid.UUID) -> bool:
        async with self.databases.owner.connect() as connection:
            found = await connection.scalar(
                select(users.c.user_id).where(users.c.user_id == user_id)
            )
        return found is not None
