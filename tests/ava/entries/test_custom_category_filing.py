"""People's own categories in filing (D60): offered on drafts before Lainnya, saved and
remembered like a built-in, offered to the model's guess, and never leaving an entry under
a name that's gone: a rename carries the entries along, a delete moves them where asked."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import func, select

from ava.content.category_tables import custom_categories
from ava.content.tables import ledger_entries
from ava.deletion.owners import delete_owner_now
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.category_client import FakeCategoriser, confirm_draft, draft_entry, services_for


async def _add(
    client: httpx.AsyncClient, user_id: uuid.UUID, name: str, direction: str = "spending"
) -> str:
    body = {
        "user_id": str(user_id),
        "name": name,
        "direction": direction,
        "colour": "teal",
        "icon": "tag",
    }
    added = await client.post("/v1/categories", json=body, headers=headers())
    return added.json()["category"]["category_id"]


async def _saved_categories(databases: Databases, user_id: uuid.UUID) -> list[str]:
    async with databases.owner.connect() as connection:
        rows = await connection.scalars(
            select(ledger_entries.c.category).where(ledger_entries.c.user_id == user_id)
        )
        return sorted(rows.all())


async def _save_in(client: httpx.AsyncClient, user_id: uuid.UUID, text: str, category: str) -> None:
    draft = await draft_entry(client, user_id, text)
    saved = await confirm_draft(client, user_id, draft["draft_id"], category=category)
    assert saved["status"] == "saved"


async def test_a_draft_offers_them_before_lainnya_and_by_direction(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        await _add(client, user_id, "kopi susu")
        await _add(client, user_id, "bonus", direction="income")
        spending = await draft_entry(client, user_id, "kopi 35rb")
        income = await draft_entry(client, user_id, "gajian 5jt")
    assert spending["category_choices"][-2:] == ["Kopi Susu", "Lainnya"]
    assert income["category_choices"] == ["Gaji", "Bonus", "Pemasukan Lain"]


async def test_saving_into_one_files_the_entry_and_teaches_its_words(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        await _add(client, user_id, "jajan anak")
        await _save_in(client, user_id, "es krim 15rb", "Jajan Anak")
        later = await draft_entry(client, user_id, "es krim 20rb")
    assert await _saved_categories(databases, user_id) == ["Jajan Anak"]
    assert later["category"] == "Jajan Anak"


async def test_the_model_may_guess_one_and_still_falls_back_to_lainnya(
    databases: Databases,
) -> None:
    user_id, model = await add_person(databases.app), FakeCategoriser("Langganan")
    async with ava_client(databases.app, services_for(model)) as client:
        await _add(client, user_id, "langganan")
        draft = await draft_entry(client, user_id, "zenius premium 186rb")
    assert draft["category"] == "Langganan"
    assert "Langganan" in model.offered and model.offered[-1] == "Lainnya"


async def test_a_rename_carries_the_entries_along(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        category_id = await _add(client, user_id, "kopi susu")
        await _save_in(client, user_id, "kopi 35rb", "Kopi Susu")
        body = {"user_id": str(user_id), "name": "ngopi"}
        await client.patch(f"/v1/categories/{category_id}", json=body, headers=headers())
    assert await _saved_categories(databases, user_id) == ["Ngopi"]


async def test_a_delete_moves_the_entries_where_asked(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services_for(FakeCategoriser())) as client:
        category_id = await _add(client, user_id, "kopi susu")
        await _save_in(client, user_id, "kopi 35rb", "Kopi Susu")
        url = f"/v1/categories/{category_id}"
        to_income = await client.delete(
            url, params={"user_id": str(user_id), "move_to": "Gaji"}, headers=headers()
        )
        to_itself = await client.delete(
            url, params={"user_id": str(user_id), "move_to": "Kopi Susu"}, headers=headers()
        )
        moved = await client.delete(
            url, params={"user_id": str(user_id), "move_to": "Makan"}, headers=headers()
        )
    refused = {(each.status_code, each.json()["detail"]) for each in (to_income, to_itself)}
    assert refused == {(422, "move_to_not_fitting")}
    assert moved.json() == {"status": "deleted", "moved": 1}
    assert await _saved_categories(databases, user_id) == ["Makan"]


async def test_deleting_the_person_deletes_their_categories(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _add(client, user_id, "kopi susu")
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(tmp_path))
    async with databases.owner.connect() as connection:
        left = await connection.scalar(select(func.count()).select_from(custom_categories))
    assert left == 0
