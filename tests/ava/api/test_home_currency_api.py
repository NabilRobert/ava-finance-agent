"""GET and PUT /v1/people/{user_id}/home-currency (D39)."""

import uuid

import httpx

from ava.agreement import CURRENT_VERSION
from ava.people.approvals import TelegramPerson
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers


def _path(user_id: uuid.UUID) -> str:
    return f"/v1/people/{user_id}/home-currency"


async def _put(client: httpx.AsyncClient, user_id: uuid.UUID, currency: str) -> httpx.Response:
    return await client.put(_path(user_id), json={"home_currency": currency}, headers=headers())


async def test_a_person_changes_their_home_currency_to_yen(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        changed = await _put(client, user_id, "JPY")
        read = await client.get(_path(user_id), headers=headers())
    assert (changed.json(), read.json()) == ({"home_currency": "JPY"}, {"home_currency": "JPY"})


async def test_a_currency_other_than_rupiah_or_yen_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await _put(client, user_id, "USD")
    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY


async def test_an_unknown_person_has_no_home_currency(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        changed = await _put(client, uuid.uuid4(), "JPY")
        read = await client.get(_path(uuid.uuid4()), headers=headers())
    assert (changed.status_code, read.status_code) == (404, 404)


async def test_the_home_currency_needs_the_caller_key(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await client.put(
            _path(user_id), json={"home_currency": "JPY"}, headers=headers(caller_key=None)
        )
    assert response.is_client_error


async def test_a_newcomer_may_set_it_straight_away(databases: Databases) -> None:
    newcomer = TelegramPerson(telegram_user_id=4242, display_name="New", username=None)
    async with ava_client(databases.app) as client:
        person = await client.post(
            "/v1/people/telegram",
            json={**newcomer.__dict__, "accepted_version": CURRENT_VERSION, "channel": "bot"},
            headers=headers(),
        )
        assert person.json()["status"] == "approved"
        changed = await _put(client, uuid.UUID(person.json()["user_id"]), "JPY")
    assert changed.json() == {"home_currency": "JPY"}
