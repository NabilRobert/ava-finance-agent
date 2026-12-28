"""An approved payment leaves a record when the account is deleted (D145): what was paid and
the name they had, with no link to a person, for ten years, and counted in the income."""

import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import RowMapping, delete, insert, select

from ava.content.payment_tables import kept_payments, payment_requests
from ava.content.tables import users
from ava.deletion.owner_jobs import run_purge
from ava.deletion.owners import cancel_deletion, delete_owner_now, request_deletion
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import DeletionRequester, OwnerKind
from ava.payments import decisions
from ava.payments.decisions import mark_returned, undo
from ava.payments.income import MonthIncome, income_by_month, income_csv, income_lines
from ava.payments.kept_payments import NAMES_KEPT_FROM_VERSION, RECORD_RETENTION, forget_old_records
from ava.people.approvals import block_person
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.payments import (
    STARTS_ON,
    Payer,
    add_payer,
    add_telegram,
    approved,
    signed_up,
    with_a_proof,
)

NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # in Jakarta
LATER = datetime(2027, 5, 1, 18, tzinfo=UTC)  # already 2 May in Jakarta


async def _delete(databases: Databases, payer: Payer, folder: Path) -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
    await delete_owner_now(databases.owner, owner, LATER, FileStore(folder))


async def _records(databases: Databases) -> list[RowMapping]:
    async with databases.app.connect() as connection:
        return list((await connection.execute(select(kept_payments))).mappings())


async def _named_payer(databases: Databases, version: int = NAMES_KEPT_FROM_VERSION) -> Payer:
    payer = await add_payer(databases)
    await add_telegram(databases, payer.user_id, "Contoh Orang", version)
    return payer


async def test_an_approved_payment_leaves_a_record_of_what_was_paid_and_by_whom(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await _named_payer(databases)
    request = await approved(databases, payer, NOON, months=3)
    await _delete(databases, payer, tmp_path)
    [record] = await _records(databases)
    assert dict(record) == {
        "request_id": request.request_id,
        "approved_at": NOON,
        "code": request.code,
        "plan": "pribadi",
        "months": 3,
        "amount_minor": 120_000,
        "currency": "IDR",
        "returned_at": None,
        "first_day": request.first_day,
        "last_day": request.last_day,
        "username": "contoh_orang",
        "display_name": "Contoh Orang",
        "deleted_on": date(2027, 5, 2),
    }


async def test_a_payment_never_approved_or_undone_leaves_nothing(
    databases: Databases, tmp_path: Path
) -> None:
    unpaid, waiting, undone = [await add_payer(databases) for _ in range(3)]
    await signed_up(databases, unpaid, NOON)
    await with_a_proof(databases, waiting, NOON)
    request = await approved(databases, undone, NOON)
    async with databases.app.begin() as connection:
        await undo(connection, request.request_id, NOON, STARTS_ON)
    for payer in (unpaid, waiting, undone):
        await _delete(databases, payer, tmp_path)
    assert await _records(databases) == []


async def test_a_deletion_taken_back_in_its_grace_period_leaves_nothing(
    databases: Databases,
) -> None:
    payer = await _named_payer(databases)
    await approved(databases, payer, NOON)
    owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
    async with databases.app.begin() as connection:
        await request_deletion(connection, owner, LATER)
        await cancel_deletion(connection, owner, [DeletionRequester.PERSON])
    assert await _records(databases) == []


async def test_a_deletion_done_again_after_a_restore_keeps_one_record(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await _named_payer(databases)
    await approved(databases, payer, NOON)
    async with databases.owner.connect() as connection:
        person = (await connection.execute(select(users))).mappings().one()
        payment = (await connection.execute(select(payment_requests))).mappings().one()
    await _delete(databases, payer, tmp_path)
    before = await _records(databases)
    restored: Mapping[str, object] = {**payment, "period_id": None}
    async with databases.owner.begin() as connection:
        await connection.execute(insert(users).values(**person))
        await connection.execute(insert(payment_requests).values(**restored))
    await _delete(databases, payer, tmp_path)
    assert await _records(databases) == before


@pytest.mark.parametrize("why", ["older agreement", "blocked"])
async def test_a_name_that_may_not_stay_is_left_out(
    databases: Databases, tmp_path: Path, why: str
) -> None:
    version = NAMES_KEPT_FROM_VERSION - (1 if why == "older agreement" else 0)
    payer = await _named_payer(databases, version)
    await approved(databases, payer, NOON)
    if why == "blocked":
        async with databases.app.begin() as connection:
            await block_person(connection, payer.user_id, NOON)
        async with databases.owner.begin() as connection:  # the deletion wants a blocked-list key
            await connection.execute(users.update().values(approval_status="approved"))
    await _delete(databases, payer, tmp_path)
    [record] = await _records(databases)
    assert (record["username"], record["display_name"]) == (None, None)
    assert record["amount_minor"] == 40_000


async def test_income_stays_the_same_after_the_account_is_gone(
    databases: Databases, tmp_path: Path
) -> None:
    staying, leaving, refunded = [await _named_payer(databases) for _ in range(3)]
    for payer in (staying, leaving):
        await approved(databases, payer, NOON)
    extra = await approved(databases, refunded, NOON)
    async with databases.app.begin() as connection:
        await mark_returned(connection, extra.request_id, NOON)
    for payer in (leaving, refunded):
        await _delete(databases, payer, tmp_path)
    async with databases.app.connect() as connection:
        lines = await income_lines(connection)
    assert income_by_month(lines) == [MonthIncome(date(2027, 3, 1), "IDR", 2, 80_000, 1, 40_000)]
    gone = [line for line in income_csv(lines).splitlines() if line.endswith(",2027-05-02")]
    assert len(gone) == 2
    assert all(",,contoh_orang,Contoh Orang,pribadi," in line for line in gone)


async def test_a_deleted_persons_code_is_never_given_out_again(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draws = iter([5, 5, 6])

    def drawn(_: int) -> int:
        return next(draws)

    monkeypatch.setattr(decisions.secrets, "randbelow", drawn)
    leaving, newcomer = await add_payer(databases), await add_payer(databases)
    first = await approved(databases, leaving, NOON)
    await _delete(databases, leaving, tmp_path)
    second = await approved(databases, newcomer, NOON)
    assert second.code is not None
    assert (first.code != second.code, next(draws, None)) == (True, None)


async def _add_record(databases: Databases, approved_at: datetime) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(kept_payments).values(
                request_id=uuid.uuid4(),
                approved_at=approved_at,
                code="12345",
                plan="pribadi",
                months=1,
                amount_minor=40_000,
                currency="IDR",
                deleted_on=approved_at.date(),
            )
        )


async def test_a_record_goes_ten_years_after_the_approval(databases: Databases) -> None:
    await _add_record(databases, NOON)
    for wait, removed in ((RECORD_RETENTION, 0), (RECORD_RETENTION + timedelta(seconds=1), 1)):
        async with databases.owner.begin() as connection:
            assert await forget_old_records(connection, NOON + wait) == removed


async def test_the_nightly_purge_removes_old_records(databases: Databases, tmp_path: Path) -> None:
    await _add_record(databases, datetime(2010, 1, 1, tzinfo=UTC))
    owner_url = databases.owner.url.render_as_string(hide_password=False)
    run = await run_purge(AvaSettings(owner_database_url=owner_url, files_dir=tmp_path))
    assert (run.payment_records, await _records(databases)) == (1, [])


async def test_yosans_own_login_can_only_read_records(databases: Databases) -> None:
    await _add_record(databases, NOON)
    with pytest.raises(Exception, match="permission denied"):
        async with databases.app.begin() as connection:
            await connection.execute(delete(kept_payments))
