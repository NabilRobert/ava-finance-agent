"""The free month once per person (src/ava/plans/free_month_list.py, D160): an account deleted
after its free month began leaves fingerprints of its identifiers, and a newcomer who matches
one starts in the 3 extra days. Never for a test user, set once, and paid days stay."""

import base64
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select, update

from ava.content.blocked_tables import free_month_fingerprints
from ava.content.tables import users
from ava.deletion.owners import (
    GRACE_PERIOD,
    DeletionLists,
    delete_owner_now,
    purge_due_deletions,
    request_deletion,
)
from ava.deletion.restore_list import export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind
from ava.plans.free_month_list import (
    FreeMonthList,
    free_month_list_key,
    keep_free_month_used,
    note_if_free_month_used,
)
from ava.plans.plan_on import plan_on

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY
from ...support.bot_conversation import PERSON_ID, talk_to_bot
from ...support.payments import STARTS_ON
from ...support.plans import add_paid_period, person_who_joined

MASTER = base64.b64decode(MASTER_KEY)
LIST = FreeMonthList(free_month_list_key(MASTER), STARTS_ON)
TELEGRAM_ID = 555_001
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 in Jakarta


async def _with_telegram(
    databases: Databases,
    telegram_id: int | None,
    is_test_user: bool = False,
    free_month_ends_on: date | None = None,
) -> uuid.UUID:
    user_id = await person_who_joined(databases, NOW - timedelta(days=60))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(
                telegram_user_id=telegram_id,
                is_test_user=is_test_user,
                free_month_ends_on=free_month_ends_on,
            )
        )
    return user_id


async def _kept(databases: Databases, user_id: uuid.UUID, free_month: FreeMonthList) -> bool:
    async with databases.owner.begin() as connection:
        kept = await keep_free_month_used(connection, free_month, user_id, NOW)
        # The deletion would take the account; here its Telegram is freed for the newcomer.
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(telegram_user_id=None)
        )
    return kept


async def _noted(databases: Databases, user_id: uuid.UUID, now: datetime = NOW) -> date | None:
    async with databases.app.begin() as connection:
        await note_if_free_month_used(connection, MASTER, user_id, now)
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == user_id)
        )


async def test_a_newcomer_with_a_listed_telegram_starts_in_the_extra_days(
    databases: Databases,
) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID)
    assert await _kept(databases, gone, LIST)
    newcomer = await person_who_joined(databases, NOW - timedelta(minutes=5))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == newcomer).values(telegram_user_id=TELEGRAM_ID)
        )
    assert await _noted(databases, newcomer) == date(2027, 3, 9)  # the day before the match
    async with databases.app.connect() as connection:
        today = await plan_on(connection, newcomer, NOW, STARTS_ON)
    assert today is not None and (today.reason, today.ends_on) == ("grace", date(2027, 3, 9))


async def test_with_plans_never_started_nothing_is_kept(databases: Databases) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID)
    assert not await _kept(databases, gone, FreeMonthList(LIST.key, None))


async def test_a_test_user_leaves_nothing_on_the_list(databases: Databases) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID, is_test_user=True)
    assert not await _kept(databases, gone, LIST)


async def test_a_test_user_who_matches_keeps_a_full_month(databases: Databases) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID)
    await _kept(databases, gone, LIST)
    tester = await _with_telegram(databases, TELEGRAM_ID, is_test_user=True)
    assert await _noted(databases, tester) is None


async def test_the_day_is_set_once_and_never_moved(databases: Databases) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID)
    await _kept(databases, gone, LIST)
    newcomer = await _with_telegram(databases, TELEGRAM_ID)
    first = await _noted(databases, newcomer)
    assert await _noted(databases, newcomer, NOW + timedelta(days=5)) == first


async def test_someone_never_listed_keeps_a_full_month(databases: Databases) -> None:
    newcomer = await _with_telegram(databases, TELEGRAM_ID)
    assert await _noted(databases, newcomer) is None


async def test_a_used_free_month_leaves_paid_days_as_they_are(databases: Databases) -> None:
    newcomer = await _with_telegram(databases, None, free_month_ends_on=date(2027, 3, 9))
    await add_paid_period(databases, newcomer, date(2027, 3, 10), date(2027, 4, 9))
    async with databases.app.connect() as connection:
        today = await plan_on(connection, newcomer, NOW, STARTS_ON)
    assert today is not None and (today.reason, today.ends_on) == ("paid", date(2027, 4, 9))


async def test_the_purge_keeps_the_fingerprints_of_whom_it_deletes(
    databases: Databases, tmp_path: Path
) -> None:
    gone = await _with_telegram(databases, TELEGRAM_ID)
    asked = datetime.now(UTC)
    async with databases.app.begin() as connection:
        await request_deletion(connection, Owner(kind=OwnerKind.USER, owner_id=gone), asked)
    lists = DeletionLists(free_month=LIST)
    later = asked + GRACE_PERIOD + timedelta(minutes=1)
    run = await purge_due_deletions(databases.owner, later, FileStore(tmp_path), lists=lists)
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(free_month_fingerprints))
    assert (len(run.deleted), kept) == (1, 1)


async def test_signing_up_on_telegram_again_finds_the_used_free_month(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as first:
        await first.agree_and_set_up()
        gone = await first.user_id()
    await _kept(databases, gone, LIST)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == gone).values(telegram_user_id=PERSON_ID + 1)
        )
    async with talk_to_bot(databases, tmp_path, is_paying=True) as again:
        await again.agree_and_set_up()
        async with databases.owner.connect() as connection:
            ends_on = await connection.scalar(
                select(users.c.free_month_ends_on).where(users.c.user_id == await again.user_id())
            )
    assert ends_on is not None


async def test_a_restored_person_deleted_again_stays_on_the_list(
    databases: Databases, tmp_path: Path
) -> None:
    """A backup from before their deletion brings them back; deleting them again keeps their
    fingerprints, which the backup may predate."""
    files, list_file = FileStore(tmp_path / "files"), tmp_path / "deleted-owners.txt"
    gone = await _with_telegram(databases, TELEGRAM_ID)
    owner = Owner(kind=OwnerKind.USER, owner_id=gone)
    await delete_owner_now(databases.owner, owner, NOW, files, DeletionLists())
    await export_deleted(databases.owner, list_file)
    async with databases.owner.begin() as connection:
        await connection.execute(
            users.insert().values(
                user_id=gone, created_at=NOW - timedelta(days=60), telegram_user_id=TELEGRAM_ID
            )
        )
        await connection.execute(delete(deletions).where(deletions.c.owner_id == gone))
    plan = await plan_reapply(databases.owner, list_file)
    await reapply_deleted(databases.owner, plan, files, DeletionLists(free_month=LIST))
    async with databases.owner.connect() as connection:
        listed = await connection.scalar(select(func.count()).select_from(free_month_fingerprints))
    assert listed == 1
