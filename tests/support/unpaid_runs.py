"""The unpaid deletion job on a test's throwaway database, a day at a time (D160)."""

import base64
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import select

from ava.content.tables import users
from ava.deletion.owners import DeletionLists
from ava.deletion.start_day import is_start_day_right
from ava.deletion.unpaid_alerts import SendAlert
from ava.deletion.unpaid_job import UnpaidJob, UnpaidRun, UnpaidSwitches, delete_unpaid_accounts
from ava.entries.file_store import FileStore
from ava.plans.free_month_list import FreeMonthList, free_month_list_key

from ..conftest import Databases
from .ava_client import MASTER_KEY
from .unpaid import STARTS_ON, noon

# The free-month list with the tests' own master key, as owner_jobs.py makes it on a server.
FREE_MONTH_LIST = FreeMonthList(free_month_list_key(base64.b64decode(MASTER_KEY)), STARTS_ON)
WITH_THE_KEY = DeletionLists(free_month=FREE_MONTH_LIST)


async def keep_start_day(databases: Databases, starts_on: date) -> None:
    """The job has seen `starts_on` on that very day."""
    unheard: list[str] = []
    assert await is_start_day_right(databases.owner, starts_on, noon(starts_on), unheard.append)
    assert unheard == []


class Runs:
    """The job on this test's database, and what the admin heard. Unless told, it saw
    STARTS_ON when plans started, as the daily job on a server does."""

    def __init__(
        self, databases: Databases, files_dir: Path, *, sees_the_start_first: bool = True
    ) -> None:
        self.databases = databases
        self.files = FileStore(files_dir)
        self.heard: list[str] = []
        self.sees_the_start_first = sees_the_start_first

    async def on(
        self,
        day: date,
        *,
        is_deletion_on: bool = True,
        starts_on: date | None = STARTS_ON,
        send: SendAlert | None = None,  # None: the admin hears it
        lists: DeletionLists = WITH_THE_KEY,
    ) -> UnpaidRun:
        if self.sees_the_start_first:
            self.sees_the_start_first = False
            await keep_start_day(self.databases, STARTS_ON)
        switches = UnpaidSwitches(starts_on, is_deletion_on)
        return await delete_unpaid_accounts(
            UnpaidJob(
                self.databases.owner,
                noon(day),
                self.files,
                switches,
                send or self.heard.append,
                lists,
            )
        )

    async def has(self, user_id: uuid.UUID) -> bool:
        async with self.databases.owner.connect() as connection:
            found = await connection.scalar(
                select(users.c.user_id).where(users.c.user_id == user_id)
            )
        return found is not None
