"""A person's payments go with them, files too (D133): on deletion, again after a restore,
and a year after a decision. Files no row claims go as well. The export has the payments,
without the proofs."""

import os
import time
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, update

from ava.content.payment_tables import payment_proofs, payment_requests
from ava.content.tables import users
from ava.deletion.owner_jobs import run_purge
from ava.deletion.owners import delete_owner_now
from ava.deletion.restore_list import export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind
from ava.payments.proof_files import PROOF_RETENTION, purge_proofs
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    send_proof,
)


def _files(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file()]


def _made_old(paths: list[Path]) -> None:
    yesterday = time.time() - timedelta(days=1).total_seconds()
    for path in paths:
        os.utime(path, (yesterday, yesterday))


async def _pay(databases: Databases, folder: Path, action: str | None = None) -> Payer:
    """Someone with one proof sent, and the admin's `action` on it."""
    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=folder) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        if action is not None:
            await decide(client, request_id, action, {"reason": "Fotonya buram"})
    return payer


async def _rows(databases: Databases) -> tuple[int, int]:
    async with databases.owner.connect() as connection:
        requests = await connection.scalar(select(func.count()).select_from(payment_requests))
        proofs = await connection.scalar(select(func.count()).select_from(payment_proofs))
    return requests or 0, proofs or 0


async def test_deleting_a_person_removes_their_payments_and_proof_files(
    databases: Databases, tmp_path: Path
) -> None:
    leaving = await _pay(databases, tmp_path, "approve")
    await _pay(databases, tmp_path)
    owner = Owner(kind=OwnerKind.USER, owner_id=leaving.user_id)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(tmp_path))
    assert await _rows(databases) == (1, 1)
    assert len(_files(tmp_path)) == 1


async def test_a_restored_persons_payments_and_proof_files_are_deleted_again(
    databases: Databases, tmp_path: Path
) -> None:
    folder, list_file = tmp_path / "files", tmp_path / "deleted-owners.txt"
    payer = await _pay(databases, folder)
    async with databases.owner.connect() as connection:
        request = (await connection.execute(select(payment_requests))).mappings().one()
        proof = (await connection.execute(select(payment_proofs))).mappings().one()
    (file,) = _files(folder)
    sealed = file.read_bytes()
    owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(folder))
    await export_deleted(databases.owner, list_file)
    async with databases.owner.begin() as connection:  # a backup from before the deletion
        joined = datetime.now(UTC) - timedelta(days=60)
        await connection.execute(users.insert().values(user_id=payer.user_id, created_at=joined))
        await connection.execute(payment_requests.insert().values(**request))
        await connection.execute(payment_proofs.insert().values(**proof))
        await connection.execute(delete(deletions).where(deletions.c.owner_id == payer.user_id))
    file.write_bytes(sealed)
    plan = await plan_reapply(databases.owner, list_file)
    await reapply_deleted(databases.owner, plan, FileStore(folder))
    assert (await _rows(databases), _files(folder)) == ((0, 0), [])


@pytest.mark.parametrize(
    ("action", "kept"), [("approve", 0), ("reject", 0), (None, 1)], ids=["yes", "no", "undecided"]
)
async def test_a_proof_goes_a_year_after_the_decision_and_the_payment_stays(
    databases: Databases, tmp_path: Path, action: str | None, kept: int
) -> None:
    await _pay(databases, tmp_path, action)
    _made_old(_files(tmp_path))
    later = datetime.now(UTC) + PROOF_RETENTION + timedelta(days=1)
    await purge_proofs(databases.owner, FileStore(tmp_path), later)
    assert await _rows(databases) == (1, kept)
    assert len(_files(tmp_path)) == kept


async def test_a_new_proof_after_an_old_rejection_is_kept(
    databases: Databases, tmp_path: Path
) -> None:
    await _pay(databases, tmp_path)
    long_ago = datetime.now(UTC) - PROOF_RETENTION - timedelta(days=30)
    async with databases.owner.begin() as connection:  # rejected long ago, then sent again
        await connection.execute(update(payment_requests).values(decided_at=long_ago))
    _made_old(_files(tmp_path))
    await purge_proofs(databases.owner, FileStore(tmp_path), datetime.now(UTC))
    assert (await _rows(databases), len(_files(tmp_path))) == ((1, 1), 1)


async def test_a_file_left_by_a_crash_goes_and_one_being_saved_stays(
    databases: Databases, tmp_path: Path
) -> None:
    await _pay(databases, tmp_path)
    (claimed,) = _files(tmp_path)
    shard = tmp_path / "payment-proofs" / "ab"
    shard.mkdir(exist_ok=True)
    left, half_written, being_saved = [
        shard / f"{uuid.uuid4()}{ending}" for ending in (".sealed", ".sealed.partial", ".sealed")
    ]
    for path in (left, half_written, being_saved):
        path.write_bytes(b"sealed")
    _made_old([claimed, left, half_written])
    removed = await purge_proofs(databases.owner, FileStore(tmp_path), datetime.now(UTC))
    assert removed == 2
    assert set(_files(tmp_path)) == {claimed, being_saved}


async def test_the_purge_never_touches_a_receipt(databases: Databases, tmp_path: Path) -> None:
    receipt = tmp_path / "ab" / f"{uuid.uuid4()}.sealed"
    receipt.parent.mkdir()
    receipt.write_bytes(b"sealed")
    _made_old([receipt])
    await purge_proofs(databases.owner, FileStore(tmp_path), datetime.now(UTC))
    assert receipt.exists()


async def test_the_nightly_purge_removes_proof_files(databases: Databases, tmp_path: Path) -> None:
    left = tmp_path / "payment-proofs" / "ab" / f"{uuid.uuid4()}.sealed"
    left.parent.mkdir(parents=True)
    left.write_bytes(b"sealed")
    _made_old([left])
    owner_url = databases.owner.url.render_as_string(hide_password=False)
    run = await run_purge(AvaSettings(owner_database_url=owner_url, files_dir=tmp_path))
    assert (run.proof_files, left.exists()) == (1, False)


async def test_the_export_lists_payments_without_codes_or_proofs(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await _pay(databases, tmp_path, "approve")
    async with paying_ava(databases, files_dir=tmp_path) as client:
        code = (await client.get(payer.path, headers=headers())).json()["request"]["code"]
        params = {"user_id": str(payer.user_id)}
        response = await client.get("/v1/exports", params=params, headers=headers())
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        names, text = archive.namelist(), archive.read("paket.csv").decode()
    assert sorted(names) == ["akun.csv", "catatan.csv", "paket.csv"]  # a payer has a username
    assert "pribadi,1,40000,IDR,approved" in text
    assert code not in text


async def test_someone_who_never_signed_up_gets_no_payments_file(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        params = {"user_id": str(payer.user_id)}
        response = await client.get("/v1/exports", params=params, headers=headers())
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        assert sorted(archive.namelist()) == ["akun.csv", "catatan.csv"]
