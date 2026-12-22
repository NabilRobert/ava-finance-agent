"""Deleting a business member clears their id from the business's rows (bug 35): its
requests, and the admin's fixes to its entries (entry_fixes.user_id, migration 0049). The
business keeps the entries and the fixes."""

import uuid
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import Table, func, select

from ava.content.fix_tables import entry_fixes
from ava.content.tables import ledger_entries
from ava.deletion.owners import delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import SCHEMA_VERSION, requests
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.support.ava_client import add_person


async def _member_with_a_fixed_business_entry(databases: Databases) -> uuid.UUID:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id)
    now, entry_id, request_id = datetime.now(UTC), uuid.uuid4(), uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=request_id, user_id=member, business_id=business_id, kind="draft",
                status="succeeded", started_at=now, schema_version=SCHEMA_VERSION, updated_at=now,
            )
        )  # fmt: skip
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id, business_id=business_id, transaction_name="Sewa toko",
                amount_minor=1_000_000, currency="IDR", occurred_on=date(2026, 12, 1),
            )
        )  # fmt: skip
        await connection.execute(
            entry_fixes.insert().values(
                fix_id=uuid.uuid4(), entry_id=entry_id, user_id=member, business_id=business_id,
                admin_id=uuid.uuid4(), fixed_at=now,
                changes={"category": {"before": "Makan", "after": "Sewa"}},
            )
        )  # fmt: skip
    owner = Owner(kind=OwnerKind.USER, owner_id=member)
    await delete_owner_now(databases.owner, owner, now, FileStore(Path("/nonexistent")))
    return member


async def _count(databases: Databases, table: Table, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).select_from(table).where(table.c.user_id == user_id)  # type: ignore[attr-defined]
        return await connection.scalar(query) or 0


async def test_control_the_business_requests_lose_the_deleted_members_id(
    databases: Databases,
) -> None:
    member = await _member_with_a_fixed_business_entry(databases)
    assert await _count(databases, requests, member) == 0


async def test_the_business_entry_fixes_lose_the_deleted_members_id(databases: Databases) -> None:
    member = await _member_with_a_fixed_business_entry(databases)
    assert await _count(databases, entry_fixes, member) == 0
