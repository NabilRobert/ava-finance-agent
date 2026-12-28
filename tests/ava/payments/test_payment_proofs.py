"""The proof of a transfer (D133): checked and sealed like a receipt, never counted as one,
at most three a try, and gone without a trace when it can't be kept."""

import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from ava.content.payment_tables import payment_proofs
from ava.content.tables import attachments
from ava.crypto import Sealed
from ava.entries import receipt_room
from ava.entries.file_store import FileStore
from ava.metadata.tables import requests

from ...conftest import Databases
from ...support.ava_client import admin_headers, headers, jpeg
from ...support.payments import (
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    request_states,
    send_proof,
)

PDF = b"%PDF-1.7 made up"


def _files(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file()]


async def _count(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(select(func.count()).select_from(payment_proofs))
    return found or 0


async def _waiting_items(client: httpx.AsyncClient) -> list[dict[str, object]]:
    response = await client.get("/v1/admin/payments", headers=admin_headers())
    return response.json()["items"]


async def _open(client: httpx.AsyncClient, request_id: str, proof_id: str) -> httpx.Response:
    path = f"/v1/admin/payments/{request_id}/proofs/{proof_id}"
    return await client.get(path, headers=admin_headers())


async def _sent(client: httpx.AsyncClient, payer: Payer, content: bytes) -> tuple[str, str]:
    """A new request with `content` as its proof: the request's id and the proof's."""
    request_id = (await post_sign_up(client, payer)).json()["request_id"]
    await send_proof(client, payer, content)
    path = f"/v1/admin/payments?q={payer.user_id.hex[:6]}"
    item = (await client.get(path, headers=admin_headers())).json()["items"][0]
    return request_id, item["proofs"][0]["proof_id"]


async def test_a_proof_moves_the_request_to_the_admins_list(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        before = await _waiting_items(client)
        response = await send_proof(client, payer)
        after = await _waiting_items(client)
    assert (response.status_code, response.json()["state"]) == (200, "proof_sent")
    assert response.json()["proofs_left"] == 2
    assert (len(before), len(after)) == (0, 1)


async def test_the_admin_opens_the_photo_shrunk_and_safe_to_show(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        opened = await _open(client, *await _sent(client, payer, jpeg()))
    assert (opened.status_code, opened.headers["content-type"]) == (200, "image/webp")
    assert opened.headers["content-disposition"].startswith("inline;")
    assert opened.headers["cache-control"] == "private, no-store"
    assert opened.headers["x-content-type-options"] == "nosniff"


async def test_a_pdf_proof_is_kept_as_sent_and_only_downloads(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        opened = await _open(client, *await _sent(client, payer, PDF))
    assert (opened.content, opened.headers["content-type"]) == (PDF, "application/pdf")
    assert opened.headers["content-disposition"].startswith("attachment;")


async def test_a_proof_opens_only_under_its_own_request(databases: Databases) -> None:
    one, other = await add_payer(databases), await add_payer(databases)
    async with paying_ava(databases) as client:
        _, proof_id = await _sent(client, one, PDF)
        others_request, _ = await _sent(client, other, PDF)
        wrong = await _open(client, others_request, proof_id)
        nothing = await _open(client, others_request, str(uuid.uuid4()))
    assert (wrong.status_code, nothing.status_code) == (404, 404)


async def test_the_file_on_disk_is_sealed_and_apart_from_receipts(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await _sent(client, payer, PDF)
    (kept,) = _files(tmp_path)
    assert kept.is_relative_to(tmp_path / "payment-proofs")
    assert b"made up" not in kept.read_bytes()


async def test_a_proof_is_neither_a_receipt_nor_a_request_the_admin_reads(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await _sent(client, payer, PDF)
    async with databases.owner.connect() as connection:
        receipts = await connection.scalar(select(func.count()).select_from(attachments))
        recorded = await connection.scalar(select(func.count()).select_from(requests))
    assert (receipts, recorded) == (0, 0)


async def test_the_fourth_proof_of_a_try_is_refused(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        for width in (100, 200, 300):
            assert (await send_proof(client, payer, jpeg(width, 100))).status_code == 200
        fourth = await send_proof(client, payer, jpeg(400, 100))
    assert (fourth.status_code, fourth.json()["reason"]) == (409, "too_many_files")
    assert await _count(databases) == 3


async def test_the_same_file_twice_is_kept_once(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        await send_proof(client, payer, PDF)
        again = await send_proof(client, payer, PDF)
    assert (again.status_code, again.json()["proofs_left"]) == (200, 2)
    assert await _count(databases) == 1


async def test_after_a_rejection_three_new_proofs_fit_and_the_same_file_counts(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    photos = [jpeg(width, 100) for width in (100, 200, 300)]
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        for photo in photos:
            await send_proof(client, payer, photo)
        rejected = await decide(client, request_id, "reject", {"reason": "Fotonya buram"})
        again = [await send_proof(client, payer, photo) for photo in photos]
    assert rejected.json()["request"]["proofs_left"] == 3
    assert [each.json()["proofs_left"] for each in again] == [2, 1, 0]
    assert again[0].json()["state"] == "proof_sent"
    assert again[0].json()["reject_reason"] is None


@pytest.mark.parametrize(
    ("content", "status", "reason"),
    [
        (b"not an image", 415, "unsupported_file_type"),
        (b"%PDF-" + b"0" * (2 * 1024 * 1024), 413, "file_too_large"),
        (b"0" * (10 * 1024 * 1024 + 1), 413, "file_too_large"),
        (b"0" * (11 * 1024 * 1024), 413, "file_too_large"),  # refused before it is read
    ],
)
async def test_a_file_a_receipt_couldnt_be_is_refused_and_leaves_nothing(
    databases: Databases, tmp_path: Path, content: bytes, status: int, reason: str
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await post_sign_up(client, payer)
        response = await send_proof(client, payer, content)
    assert (response.status_code, response.json()["reason"]) == (status, reason)
    assert await request_states(databases, payer) == ["waiting_payment"]
    assert (await _count(databases), _files(tmp_path)) == (0, [])


async def test_a_disk_that_fails_leaves_no_row_and_no_file(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_error(*_: object) -> None:
        raise OSError("no space left on device")

    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await post_sign_up(client, payer)
        monkeypatch.setattr(FileStore, "write", disk_error)
        response = await send_proof(client, payer)
    assert response.status_code == 503
    assert await request_states(databases, payer) == ["waiting_payment"]
    assert (await _count(databases), _files(tmp_path)) == (0, [])


async def test_a_failure_after_the_file_is_written_removes_the_file(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write = FileStore.write

    def write_then_fail(store: FileStore, file_id: uuid.UUID, sealed: Sealed) -> None:
        write(store, file_id, sealed)
        assert len(_files(tmp_path)) == 1
        raise OSError("the disk went away")

    payer = await add_payer(databases)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await post_sign_up(client, payer)
        monkeypatch.setattr(FileStore, "write", write_then_fail)
        response = await send_proof(client, payer)
    assert response.status_code == 503
    assert (await _count(databases), _files(tmp_path)) == (0, [])


async def test_a_nearly_full_disk_takes_no_proof(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    payer = await add_payer(databases)
    monkeypatch.setattr(receipt_room, "MIN_FREE_DISK_BYTES", 2**62)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        response = await send_proof(client, payer)
    assert (response.status_code, response.json()["reason"]) == (503, "overloaded")


async def test_a_proof_with_no_request_or_after_approval_says_so(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        nothing_open = await send_proof(client, payer)
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        await decide(client, request_id, "approve")
        too_late = await send_proof(client, payer, PDF)
    assert (nothing_open.status_code, nothing_open.json()["reason"]) == (409, "no_open_request")
    assert (too_late.status_code, too_late.json()["reason"]) == (409, "already_approved")


async def test_the_proof_routes_need_the_admins_key(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id, proof_id = await _sent(client, payer, PDF)
        path = f"/v1/admin/payments/{request_id}/proofs/{proof_id}"
        response = await client.get(path, headers=headers())
    assert response.status_code == 401
