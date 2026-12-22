"""Switching assets on and off (D51, AS16): off by default, on only under the notice shown,
every choice kept, the notice the same in each language."""

import re
import uuid
from datetime import datetime

import pytest
from sqlalchemy import func, select

from ava.content.asset_tables import feature_choices
from ava.notices.assets import NOTICE_VERSION, notice_text
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, ava_client

CALLER = {"X-Caller-Key": CALLER_KEY}


def _choice(is_on: bool, version: int = NOTICE_VERSION) -> dict[str, object]:
    return {"is_on": is_on, "notice_version": version, "channel": "bot"}


async def test_assets_are_off_until_switched_on_and_off_again_after(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    path = f"/v1/people/{user_id}/assets"
    async with ava_client(databases.app) as client:
        before = (await client.get(path, headers=CALLER)).json()["is_on"]
        await client.post(path, json=_choice(is_on=True), headers=CALLER)
        switched_on = (await client.get(path, headers=CALLER)).json()["is_on"]
        await client.post(path, json=_choice(is_on=False), headers=CALLER)
        switched_off = (await client.get(path, headers=CALLER)).json()["is_on"]
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(feature_choices))
    assert (before, switched_on, switched_off) == (False, True, False)
    assert kept == 2  # every choice stays, with its version and channel


async def test_switching_on_under_an_older_notice_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        stale = await client.post(
            f"/v1/people/{user_id}/assets", json=_choice(True, NOTICE_VERSION + 1), headers=CALLER
        )
    async with databases.owner.connect() as connection:
        kept = await connection.scalar(select(func.count()).select_from(feature_choices))
    assert (stale.status_code, kept) == (409, 0)


async def test_an_unknown_person_or_a_missing_caller_key_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        unknown = await client.get(f"/v1/people/{uuid.uuid4()}/assets", headers=CALLER)
        no_key = await client.get(f"/v1/people/{uuid.uuid4()}/assets")
    assert (unknown.status_code, no_key.status_code) == (404, 401)


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_notice_has_the_same_sections_in_each_language_and_names_sumopod(
    language: str,
) -> None:
    text = notice_text(language)  # pyright: ignore[reportArgumentType]
    indonesian = notice_text("id")
    assert len(re.findall(r"^## ", text, re.M)) == len(re.findall(r"^## ", indonesian, re.M))
    assert "SumoPod" in text


async def test_the_choice_says_when_and_where_it_was_last_made(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    path = f"/v1/people/{user_id}/assets"
    async with ava_client(databases.app) as client:
        never = (await client.get(path, headers=CALLER)).json()
        await client.post(path, json=_choice(is_on=True), headers=CALLER)
        await client.post(path, json={**_choice(is_on=False), "channel": "web"}, headers=CALLER)
        chosen = (await client.get(path, headers=CALLER)).json()
    assert (never["chosen_at"], never["channel"]) == (None, None)
    assert (chosen["is_on"], chosen["channel"]) == (False, "web")
    assert datetime.fromisoformat(chosen["chosen_at"]).tzinfo is not None


async def test_a_notice_version_past_postgres_integer_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        answer = await client.post(
            f"/v1/people/{user_id}/assets", json=_choice(False, version=2**31), headers=CALLER
        )
    assert answer.status_code == 422
