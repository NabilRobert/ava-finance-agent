"""The export's account file (src/ava/people/account_export.py, D144): akun.csv holds the
person's Yosan username and nothing else, and isn't there before they have one."""

import uuid
import zipfile
from io import BytesIO

from sqlalchemy import update

from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers


async def _exported(databases: Databases, user_id: uuid.UUID) -> dict[str, str]:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/exports", params={"user_id": str(user_id)}, headers=headers()
        )
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


async def test_the_export_holds_the_username_in_akun_csv(databases: Databases) -> None:
    user_id, name = await add_person(databases.app), f"e{uuid.uuid4().hex[:12]}"
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(yosan_username=name, display_name="Citra", username="citra_tg")
        )
    exported = await _exported(databases, user_id)
    assert exported["akun.csv"].splitlines() == ["yosan_username", name]


async def test_someone_without_a_username_gets_no_akun_csv(databases: Databases) -> None:
    exported = await _exported(databases, await add_person(databases.app))
    assert "akun.csv" not in exported
