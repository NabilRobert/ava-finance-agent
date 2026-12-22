"""When a receipt's file goes wrong on the server's disk, the caller hears what happened, the
request is recorded, and a delete that has happened still counts; plus a yen home's form
draft, which is checked against the yen limit before it's made."""

import io
import uuid
import zipfile
from pathlib import Path

import httpx
from sqlalchemy import select

from ava.metadata.tables import requests, steps
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg

CALLER = {"X-Caller-Key": CALLER_KEY}


async def _attach(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    files = {"file": ("r.jpg", jpeg(64, 64), "image/jpeg")}
    return await client.post(
        "/v1/attachments", data=attach_form(user_id), files=files, headers=headers()
    )


def _damage_every_file(files_dir: Path) -> None:
    for sealed in files_dir.rglob("*.sealed"):
        sealed.write_bytes(b"\x00" * 64)


async def test_a_damaged_receipt_says_so_instead_of_a_bare_500(
    databases: Databases, tmp_path: Path
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        attached = (await _attach(client, me)).json()
        _damage_every_file(tmp_path)
        opened = await client.get(
            f"/v1/attachments/{attached['attachment_id']}",
            params={"user_id": str(me)},
            headers=CALLER,
        )
    assert opened.status_code == 410
    assert "damaged" in opened.json()["detail"]


async def test_an_export_leaves_out_a_damaged_receipt_and_still_downloads(
    databases: Databases, tmp_path: Path
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        await _attach(client, me)
        _damage_every_file(tmp_path)
        exported = await client.get("/v1/exports", params={"user_id": str(me)}, headers=CALLER)
    archive = zipfile.ZipFile(io.BytesIO(exported.content))
    assert exported.status_code == 200
    assert [name for name in archive.namelist() if name.startswith("struk")] == []
    assert "catatan.csv" in archive.namelist()


async def test_an_unusable_files_folder_is_a_503_and_a_recorded_failure(
    databases: Databases, tmp_path: Path
) -> None:
    me = await add_person(databases.app)
    not_a_folder = tmp_path / "files"
    not_a_folder.write_text("in the way")
    async with ava_client(databases.app, files_dir=not_a_folder) as client:
        response = await _attach(client, me)
    assert (response.status_code, response.json()["status"]) == (503, "failed")
    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(requests.c.status))
        store_error = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "store")
        )
    assert (status, store_error) == ("failed", "database_error")


async def test_a_deleted_entry_stays_deleted_when_its_file_cant_be_removed(
    databases: Databases, tmp_path: Path
) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        form = attach_form(me)
        upload = {"file": ("r.jpg", jpeg(64, 64), "image/jpeg")}
        await client.post("/v1/attachments", data=form, files=upload, headers=headers())
        [shard] = [path for path in tmp_path.iterdir() if path.is_dir()]
        shard.chmod(0o500)  # the file can be read but not removed
        try:
            deleted = await client.delete(
                f"/v1/entries/{form['entry_id']}", params={"user_id": str(me)}, headers=CALLER
            )
        finally:
            shard.chmod(0o700)
        listed = await client.get("/v1/entries", params={"user_id": str(me)}, headers=CALLER)
    assert deleted.status_code == 200
    assert listed.json()["entries"] == []


async def test_a_yen_home_form_draft_over_the_yen_limit_is_refused_before_drafting(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    form = {
        "user_id": str(me),
        "transaction_name": "Laptop",
        "amount_minor": 20_000_000,  # under the rupiah limit, over ¥10,000,000
        "occurred_on": "2026-12-01",
    }
    async with ava_client(databases.app) as client:
        await client.put(
            f"/v1/people/{me}/home-currency", json={"home_currency": "JPY"}, headers=CALLER
        )
        draft = await client.post("/v1/entries/drafts/form", json=form, headers=headers())
    assert (draft.status_code, draft.json()["status"]) == (422, "amount_out_of_range")
