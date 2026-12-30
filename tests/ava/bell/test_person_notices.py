"""A person's own notices for the bell (D142): added unread with a kind and its values,
never a sentence; a once_key keeps one notice once across retries and restarts; and they go
with the person when the account is deleted."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from ava.bell.kinds import NoticeKind
from ava.bell.person_notices import add_notice
from ava.content.bell_tables import MAX_ONCE_KEY_CHARS, person_notices
from ava.deletion.owners import delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person

APPROVED_VALUES = {"plan": "pribadi", "months": 3, "starts_by": "2027-01-05"}


async def _count(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).where(person_notices.c.user_id == user_id)
        return await connection.scalar(query) or 0


async def test_a_notice_is_kept_unread_with_its_kind_and_values(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        notice_id = await add_notice(
            connection, user_id, NoticeKind.PAYMENT_APPROVED, APPROVED_VALUES
        )
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(person_notices).where(person_notices.c.notice_id == notice_id)
            )
        ).one()
    assert (row.kind, row.notice_values, row.read_at) == ("payment_approved", APPROVED_VALUES, None)


async def test_the_same_once_key_adds_one_notice_however_often_it_is_called(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    key = f"{uuid.uuid4()}:approved"
    for _ in range(3):  # a retried job, or a run started again after a restart
        async with databases.app.begin() as connection:
            await add_notice(connection, user_id, NoticeKind.PAYMENT_APPROVED, {}, once_key=key)
    assert await _count(databases, user_id) == 1


async def test_a_repeated_once_key_says_nothing_was_added(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        first = await add_notice(
            connection, user_id, NoticeKind.PLAN_DELETION_SOON, {}, once_key="k"
        )
        again = await add_notice(
            connection, user_id, NoticeKind.PLAN_DELETION_SOON, {}, once_key="k"
        )
    assert first is not None
    assert again is None


async def test_one_key_is_kept_apart_for_each_person(databases: Databases) -> None:
    first, second = await add_person(databases.app), await add_person(databases.app)
    async with databases.app.begin() as connection:
        for user_id in (first, second):
            await add_notice(
                connection, user_id, NoticeKind.PLAN_DELETION_SOON, {}, once_key="same"
            )
    assert (await _count(databases, first), await _count(databases, second)) == (1, 1)


async def test_without_a_once_key_each_call_adds_a_notice(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        for _ in range(2):
            await add_notice(connection, user_id, NoticeKind.PLAN_DELETION_SOON, {})
    assert await _count(databases, user_id) == 2


async def test_a_notice_added_in_a_failed_transaction_is_not_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    with pytest.raises(RuntimeError):
        async with databases.app.begin() as connection:
            await add_notice(connection, user_id, NoticeKind.PAYMENT_REJECTED, {"reason": "x"})
            raise RuntimeError("the approval failed after the notice")
    assert await _count(databases, user_id) == 0


@pytest.mark.parametrize("once_key", ["", "k" * (MAX_ONCE_KEY_CHARS + 1)])
async def test_an_empty_or_too_long_once_key_is_refused(
    databases: Databases, once_key: str
) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        with pytest.raises(ValueError, match="once_key"):
            await add_notice(
                connection, user_id, NoticeKind.PLAN_DELETION_SOON, {}, once_key=once_key
            )


async def test_notices_go_with_the_person_when_the_account_is_deleted(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await add_notice(connection, user_id, NoticeKind.PLAN_ENDS_SOON, {"ends_on": "2027-02-01"})
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(tmp_path))
    assert await _count(databases, user_id) == 0
