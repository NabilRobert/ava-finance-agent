"""The username routes (src/ava/api/usernames.py, D144): only for a person Ava lets in, a
save refused while frozen, "taken" as an answer rather than an error, and what was typed
kept short."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import update

from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers


def _path(user_id: uuid.UUID) -> str:
    return f"/v1/people/{user_id}/username"


async def test_a_new_person_reads_none_a_suggestion_and_all_changes(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        answer = (await client.get(_path(user_id), headers=headers())).json()
    assert (answer["username"], answer["changes_left"]) == (None, 3)
    assert answer["suggestion"].startswith("orang")


async def test_nobody_outside_yosan_can_check_a_name(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        checked = await client.get(
            f"{_path(uuid.uuid4())}/check", params={"name": "citra"}, headers=headers()
        )
    assert checked.status_code != 200


async def test_a_taken_name_answers_200_with_a_suggestion(databases: Databases) -> None:
    first, second = await add_person(databases.app), await add_person(databases.app)
    name = f"r{uuid.uuid4().hex[:12]}"
    async with ava_client(databases.app) as client:
        await client.post(_path(first), json={"username": name}, headers=headers())
        taken = await client.post(_path(second), json={"username": name}, headers=headers())
        checked = await client.get(
            f"{_path(second)}/check", params={"name": name}, headers=headers()
        )
    assert (taken.status_code, taken.json()["outcome"]) == (200, "taken")
    assert taken.json()["suggestion"] == checked.json()["suggestion"] == f"{name}2"


async def test_a_frozen_person_cannot_save_one(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(frozen_at=datetime.now(UTC))
        )
    async with ava_client(databases.app) as client:
        saved = await client.post(_path(user_id), json={"username": "citra"}, headers=headers())
    assert saved.json()["reason"] == "frozen"


async def test_something_typed_far_longer_than_a_username_is_refused(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        saved = await client.post(_path(user_id), json={"username": "a" * 201}, headers=headers())
    assert saved.status_code == 422
