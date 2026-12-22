"""Changing and deleting saved entries, and opening and deleting their receipts (D32)."""

import uuid
from pathlib import Path

import httpx
from sqlalchemy import func, select

from ava.content.tables import attachments, category_words
from ava.entries.file_store import FileStore
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg
from tests.support.entry_json import ListedEntryJson

CALLER = {"X-Caller-Key": CALLER_KEY}
PDF_BYTES = b"%PDF-1.4 a receipt"


async def _attach(
    client: httpx.AsyncClient, user_id: uuid.UUID, entry_id: uuid.UUID, file: bytes = b""
) -> str:
    """Attaches a file to the entry, saving the entry too; returns the attachment id."""
    form = attach_form(user_id, entry_id=entry_id, transaction_name="Indomaret")
    upload = {"file": ("struk.jpg", file or jpeg(400, 300), "image/jpeg")}
    response = await client.post("/v1/attachments", data=form, files=upload, headers=headers())
    return response.json()["attachment_id"]


async def _entries(client: httpx.AsyncClient, user_id: uuid.UUID) -> list[ListedEntryJson]:
    params = {"user_id": str(user_id)}
    return (await client.get("/v1/entries", params=params, headers=CALLER)).json()["entries"]


async def _change(
    client: httpx.AsyncClient, user_id: uuid.UUID, entry_id: uuid.UUID, **changes: object
) -> httpx.Response:
    body = {"user_id": str(user_id), **changes}
    return await client.patch(f"/v1/entries/{entry_id}", json=body, headers=CALLER)


async def test_a_saved_entry_takes_the_persons_changes(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        response = await _change(
            client, me, entry_id, transaction_name="Belanja bulanan", amount_minor=90_000
        )
        listed = await _entries(client, me)
    assert response.json()["entry"]["transaction_name"] == "Belanja bulanan"
    assert (listed[0]["transaction_name"], listed[0]["amount_minor"]) == ("Belanja bulanan", 90_000)


async def test_remembering_a_new_category_teaches_the_entrys_words(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        await _change(client, me, entry_id, category="Belanja", remember_category=True)
    async with databases.owner.connect() as connection:
        taught = (
            await connection.execute(select(category_words.c.word, category_words.c.category))
        ).all()
    assert [tuple(row) for row in taught] == [("indomaret", "Belanja")]


async def test_a_category_is_not_remembered_unless_asked(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        await _change(client, me, entry_id, category="Belanja")
    async with databases.owner.connect() as connection:
        count = await connection.scalar(select(func.count()).select_from(category_words))
    assert count == 0


async def test_turning_spending_into_income_drops_a_spending_category(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        await _change(client, me, entry_id, category="Belanja")
        response = await _change(client, me, entry_id, direction="income")
    assert (response.json()["entry"]["direction"], response.json()["entry"]["category"]) == (
        "income",
        None,
    )


async def test_a_category_from_the_wrong_list_is_refused(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        response = await _change(client, me, entry_id, category="Gaji")
    assert (response.status_code, response.json()["status"]) == (422, "unknown_category")


async def test_no_one_changes_or_deletes_another_persons_entry(databases: Databases) -> None:
    me, stranger, entry_id = (
        await add_person(databases.app),
        await add_person(databases.app),
        uuid.uuid4(),
    )
    async with ava_client(databases.app) as client:
        await _attach(client, me, entry_id)
        changed = await _change(client, stranger, entry_id, amount_minor=1)
        params = {"user_id": str(stranger)}
        deleted = await client.delete(f"/v1/entries/{entry_id}", params=params, headers=CALLER)
        listed = await _entries(client, me)
    assert (changed.status_code, deleted.status_code) == (404, 404)
    assert listed[0]["amount_minor"] == 125_000


async def test_deleting_an_entry_deletes_its_receipts_files_too(
    databases: Databases, tmp_path: Path
) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        attachment_id = await _attach(client, me, entry_id)
        params = {"user_id": str(me)}
        response = await client.delete(f"/v1/entries/{entry_id}", params=params, headers=CALLER)
        listed = await _entries(client, me)
    assert (response.status_code, listed) == (200, [])
    assert not FileStore(tmp_path).path_for(uuid.UUID(attachment_id)).exists()
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(attachments)) == 0


async def test_the_list_says_which_entries_have_receipts(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        attachment_id = await _attach(client, me, entry_id)
        listed = await _entries(client, me)
    receipt = listed[0]["receipts"][0]
    assert (receipt["attachment_id"], receipt["media_type"]) == (attachment_id, "image/webp")


async def test_a_receipt_opens_for_its_owner_and_no_one_else(databases: Databases) -> None:
    me, stranger, entry_id = (
        await add_person(databases.app),
        await add_person(databases.app),
        uuid.uuid4(),
    )
    async with ava_client(databases.app) as client:
        attachment_id = await _attach(client, me, entry_id)
        path = f"/v1/attachments/{attachment_id}"
        mine = await client.get(path, params={"user_id": str(me)}, headers=CALLER)
        theirs = await client.get(path, params={"user_id": str(stranger)}, headers=CALLER)
    assert (mine.status_code, mine.content[8:12]) == (200, b"WEBP")
    assert mine.headers["content-disposition"] == 'inline; filename="struk-2026-12-01.webp"'
    assert mine.headers["cache-control"] == "private, no-store"
    assert theirs.status_code == 404


async def test_a_pdf_receipt_only_downloads(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        attachment_id = await _attach(client, me, entry_id, PDF_BYTES)
        response = await client.get(
            f"/v1/attachments/{attachment_id}", params={"user_id": str(me)}, headers=CALLER
        )
    assert response.content == PDF_BYTES
    assert response.headers["content-disposition"].startswith("attachment;")


async def test_deleting_a_receipt_removes_its_file(databases: Databases, tmp_path: Path) -> None:
    me, stranger, entry_id = (
        await add_person(databases.app),
        await add_person(databases.app),
        uuid.uuid4(),
    )
    async with ava_client(databases.app, files_dir=tmp_path) as client:
        attachment_id = await _attach(client, me, entry_id)
        path = f"/v1/attachments/{attachment_id}"
        refused = await client.delete(path, params={"user_id": str(stranger)}, headers=CALLER)
        deleted = await client.delete(path, params={"user_id": str(me)}, headers=CALLER)
        listed = await _entries(client, me)
    assert (refused.status_code, deleted.status_code) == (404, 200)
    assert listed[0]["receipts"] == []
    assert not FileStore(tmp_path).path_for(uuid.UUID(attachment_id)).exists()


async def test_a_business_entry_changes_only_for_its_members(databases: Databases) -> None:
    business_id = uuid.uuid4()
    member, stranger = await add_person(databases.app, business_id), await add_person(databases.app)
    entry_id = uuid.uuid4()
    async with ava_client(databases.app) as client:
        form = attach_form(member, entry_id=entry_id, business_id=business_id)
        upload = {"file": ("struk.jpg", jpeg(400, 300), "image/jpeg")}
        await client.post("/v1/attachments", data=form, files=upload, headers=headers())
        refused = await _change(
            client, stranger, entry_id, business_id=str(business_id), amount_minor=1
        )
        changed = await _change(
            client, member, entry_id, business_id=str(business_id), amount_minor=2
        )
    assert (refused.status_code, refused.json()["reason"]) == (403, "not_a_member")
    assert changed.json()["entry"]["amount_minor"] == 2


async def test_a_changed_entry_keeps_its_place_among_the_same_days(databases: Databases) -> None:
    me = await add_person(databases.app)
    entry_ids = [uuid.uuid4() for _ in range(3)]
    async with ava_client(databases.app) as client:
        for entry_id in entry_ids:
            await _attach(client, me, entry_id)
        before = [entry["entry_id"] for entry in await _entries(client, me)]
        await _change(client, me, uuid.UUID(before[0]), amount_minor=1)
        after = [entry["entry_id"] for entry in await _entries(client, me)]
    assert after == before


async def test_an_entry_keeps_at_most_five_receipts(databases: Databases) -> None:
    me, entry_id = await add_person(databases.app), uuid.uuid4()
    async with ava_client(databases.app) as client:
        kept = [await _attach(client, me, entry_id) for _ in range(5)]
        form = attach_form(me, entry_id=entry_id, transaction_name="Indomaret")
        upload = {"file": ("struk.jpg", jpeg(400, 300), "image/jpeg")}
        sixth = await client.post("/v1/attachments", data=form, files=upload, headers=headers())
        listed = await _entries(client, me)
    assert all(kept)
    assert (sixth.status_code, sixth.json()["reason"]) == (409, "too_many_files")
    assert len(listed[0]["receipts"]) == 5
