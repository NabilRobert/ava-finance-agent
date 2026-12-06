"""Web sign-in links from the bot's /web (D30): one person, one use, ten minutes.

Ava makes and spends the tokens; the web back end turns a spent token into a
session. A token the page never posts (a link preview) spends nothing.
"""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ava.agreement import CURRENT_VERSION
from ava.approvals import TelegramPerson, register_telegram_user
from ava.web_signin import SIGNIN_LIFETIME, create_signin_token, redeem_signin_token
from ava_client import Accepting, AvaClient
from tests.ava_client import CALLER_KEY
from tests.conftest import Databases
from tests.web_harness import Web, ava_http, web_for

PERSON_ID = 4242
FROM_AVA = {"X-Requested-With": "ava"}


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _link_token(web: Web) -> str:
    client = AvaClient(web.ava, CALLER_KEY)
    person = await client.person(
        PERSON_ID, "Tester", "tester", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    return await client.signin_link(person.user_id)


async def _user_id(web: Web) -> str:
    client = AvaClient(web.ava, CALLER_KEY)
    person = await client.person(
        PERSON_ID, "Tester", "tester", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    return person.user_id


async def test_a_link_signs_its_person_in_on_the_web(web: Web) -> None:
    token = await _link_token(web)
    response = await web.browser.post("/api/login/link", json={"token": token}, headers=FROM_AVA)
    me = (await web.browser.get("/api/me")).json()
    assert response.status_code == 200
    assert (me["signed_in"], me["status"]) == (True, "pending")


async def test_a_link_works_only_once(web: Web) -> None:
    token = await _link_token(web)
    await web.browser.post("/api/login/link", json={"token": token}, headers=FROM_AVA)
    again = await web.browser.post("/api/login/link", json={"token": token}, headers=FROM_AVA)
    assert again.status_code == 401
    assert "send /web" in again.json()["detail"]


async def test_a_link_must_be_posted_from_ava_s_page(web: Web) -> None:
    token = await _link_token(web)
    response = await web.browser.post("/api/login/link", json={"token": token})
    assert response.status_code == 403


async def test_a_link_expires_after_ten_minutes(databases: Databases) -> None:
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        person = TelegramPerson(PERSON_ID, "Tester", "tester")
        user_id = (await register_telegram_user(connection, person, now)).user_id
        token = await create_signin_token(connection, user_id, now)
    late = now + SIGNIN_LIFETIME + timedelta(seconds=1)
    async with databases.app.begin() as connection:
        assert await redeem_signin_token(connection, token, late) is None
    async with databases.app.begin() as connection:
        assert await redeem_signin_token(connection, token, now) is not None  # still unused


async def test_a_new_link_stops_the_older_one(web: Web) -> None:
    first = await _link_token(web)
    second = await _link_token(web)
    old = await web.browser.post("/api/login/link", json={"token": first}, headers=FROM_AVA)
    new = await web.browser.post("/api/login/link", json={"token": second}, headers=FROM_AVA)
    assert (old.status_code, new.status_code) == (401, 200)


async def test_ava_makes_no_link_for_someone_without_telegram(web: Web) -> None:
    response = await web.ava.post(
        "/v1/people/00000000-0000-4000-8000-000000000000/signin-links",
        headers={"X-Caller-Key": CALLER_KEY},
    )
    assert response.status_code == 404


async def test_only_the_caller_key_holder_may_make_or_spend_links(web: Web) -> None:
    user_id = await _user_id(web)
    made = await web.ava.post(f"/v1/people/{user_id}/signin-links")
    spent = await web.ava.post("/v1/signin-links/redeem", json={"token": "x" * 32})
    assert (made.status_code, spent.status_code) == (401, 401)
