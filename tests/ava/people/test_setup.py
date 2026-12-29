"""The first setup after approval (D43): offered until answered or skipped, its answers kept,
and a language chosen there never overwritten by Telegram's own code."""

import uuid
from typing import TypedDict

import httpx
import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, ava_client

CALLER = {"X-Caller-Key": CALLER_KEY}


class ApprovedJson(TypedDict):
    """A newcomer let in: their id, and where to reach them (GET /v1/people/{id}/reach)."""

    user_id: str
    telegram_user_id: int | None
    language: str | None
    time_zone: str | None


def _telegram_person(telegram_user_id: int, language: str = "en") -> dict[str, str | int]:
    return {"telegram_user_id": telegram_user_id, "display_name": "Ana", "language": language}


async def _approved(client: httpx.AsyncClient, telegram_user_id: int) -> ApprovedJson:
    """Accepts the agreement as a newcomer, let in at once (D78); returns where to reach
    them, as the web reads it to send the setup."""
    joined = await client.post(
        "/v1/people/telegram",
        json=_telegram_person(telegram_user_id) | {"accepted_version": CURRENT_VERSION},
        headers=CALLER,
    )
    user_id = joined.json()["user_id"]
    reach = (await client.get(f"/v1/people/{user_id}/reach", headers=CALLER)).json()
    return {
        "user_id": user_id,
        "telegram_user_id": reach["telegram_user_id"],
        "language": reach["language"],
        "time_zone": reach["time_zone"],
    }


async def _person(
    client: httpx.AsyncClient, telegram_user_id: int, **changes: str
) -> dict[str, object]:
    found = await client.post(
        "/v1/people/telegram", json=_telegram_person(telegram_user_id, **changes), headers=CALLER
    )
    return found.json()


@pytest.mark.usefixtures("japanese_on")
async def test_an_approved_person_is_offered_the_setup_until_they_answer_it(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        approval = await _approved(client, 501)
        before = await _person(client, 501)
        setup = {
            "language": "ja",
            "home_currency": "JPY",
            "summary_at": "21:30",
            "time_zone": "JST",
        }
        saved = await client.put(
            f"/v1/people/{approval['user_id']}/setup", json=setup, headers=CALLER
        )
        after = await _person(client, 501)
    assert before["needs_setup"] is True
    assert saved.json() == {"status": "set_up"}
    assert (after["needs_setup"], after["chosen_language"]) == (False, "ja")
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(users.c.home_currency, users.c.summary_time, users.c.time_zone).where(
                    users.c.user_id == uuid.UUID(approval["user_id"])
                )
            )
        ).one()
    assert (row.home_currency, row.summary_time.isoformat(), row.time_zone) == (
        "JPY",
        "21:30:00",
        "Asia/Tokyo",
    )


async def test_skipping_the_setup_stops_it_being_offered_and_changes_nothing(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        approval = await _approved(client, 502)
        await client.put(f"/v1/people/{approval['user_id']}/setup", json={}, headers=CALLER)
        after = await _person(client, 502)
    assert (after["needs_setup"], after["chosen_language"]) == (False, None)


async def test_a_language_chosen_in_the_setup_wins_over_telegrams(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        approval = await _approved(client, 503)
        await client.put(
            f"/v1/people/{approval['user_id']}/setup", json={"language": "id"}, headers=CALLER
        )
        later = await _person(client, 503, language="en")  # Telegram still says English
    assert later["chosen_language"] == "id"


async def test_a_newcomer_s_reach_says_where_to_send_the_setup(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        approval = await _approved(client, 504)
    assert (approval["telegram_user_id"], approval["language"]) == (504, "en")


async def test_an_unknown_time_zone_or_person_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        approval = await _approved(client, 505)
        bad_zone = await client.put(
            f"/v1/people/{approval['user_id']}/setup", json={"time_zone": "PST"}, headers=CALLER
        )
        nobody = await client.put(f"/v1/people/{uuid.uuid4()}/setup", json={}, headers=CALLER)
    assert (bad_zone.status_code, nobody.status_code) == (422, 404)
