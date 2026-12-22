"""Exporting an owner's data (D38, rule 7): every entry as CSV and every receipt, one ZIP."""

import csv
import io
import uuid
import zipfile

import httpx

from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg

CALLER = {"X-Caller-Key": CALLER_KEY}


async def _attach(client: httpx.AsyncClient, user_id: uuid.UUID, name: str) -> None:
    form = attach_form(user_id, entry_id=uuid.uuid4(), transaction_name=name)
    upload = {"file": ("struk.jpg", jpeg(300, 200), "image/jpeg")}
    response = await client.post("/v1/attachments", data=form, files=upload, headers=headers())
    assert response.json()["status"] == "attached"


async def _export(client: httpx.AsyncClient, user_id: uuid.UUID, **extra: str) -> httpx.Response:
    params = {"user_id": str(user_id), **extra}
    return await client.get("/v1/exports", params=params, headers=CALLER)


def _rows(archive: zipfile.ZipFile) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(archive.read("catatan.csv").decode())))


async def test_an_export_holds_every_entry_and_every_receipt(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _attach(client, me, "Indomaret")
        await _attach(client, me, "=HYPERLINK(evil)")
        response = await _export(client, me)
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    rows = _rows(archive)
    receipts = sorted(name for name in archive.namelist() if name.startswith("struk/"))
    assert response.headers["content-disposition"].startswith("attachment;")
    assert {row["name"] for row in rows} == {"Indomaret", "'=HYPERLINK(evil)"}
    assert receipts == ["struk/struk-2026-12-01-1.webp", "struk/struk-2026-12-01-2.webp"]
    assert archive.read(receipts[0])[8:12] == b"WEBP"  # opened, not the sealed bytes


async def test_nobody_exports_anyone_elses_data(databases: Databases) -> None:
    me, someone_else = await add_person(databases.app), await add_person(databases.app)
    business_id = uuid.uuid4()
    await add_person(databases.app, business_id=business_id)
    async with ava_client(databases.app) as client:
        await _attach(client, me, "Indomaret")
        theirs = await _export(client, someone_else)
        stranger = await _export(client, someone_else, business_id=str(business_id))
    archive = zipfile.ZipFile(io.BytesIO(theirs.content))
    assert _rows(archive) == []
    assert [name for name in archive.namelist() if name.startswith("struk/")] == []
    assert stranger.status_code == 403


async def test_a_fourth_export_within_ten_minutes_is_refused(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        statuses = [(await _export(client, me)).status_code for _ in range(4)]
        refused = await _export(client, me)
    assert statuses == [200, 200, 200, 429]
    assert refused.json()["reason"] == "rate_limited"
