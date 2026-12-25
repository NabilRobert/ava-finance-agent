"""Web sign-in links from the bot's /web (D30, 2.2): one person, one use, five minutes, and
the link works only with the code shown under it in the chat.

Ava makes and spends the tokens; the web back end turns a spent token into a
session. A token the page never posts (a link preview) spends nothing.
"""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ava.agreement import CURRENT_VERSION
from ava.people.approvals import TelegramPerson, register_telegram_user
from ava.signin.web_signin import (
    SIGNIN_LIFETIME,
    WrongCode,
    create_signin_token,
    redeem_signin_token,
)
from ava_client import Accepting, AvaClient
from ava_client.signin import SigninLink

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY
from ...support.web_harness import Web, ava_http, web_for

PERSON_ID = 4242
FROM_AVA = {"X-Requested-With": "ava"}


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _link(web: Web) -> SigninLink:
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    person = await client.person(
        PERSON_ID, "Tester", "tester", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    return await client.signin_link(person.user_id)


async def _user_id(web: Web) -> str:
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    person = await client.person(
        PERSON_ID, "Tester", "tester", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    return person.user_id


def _posted(link: SigninLink, code: str | None = None) -> dict[str, str]:
    return {"token": link.token, "code": link.code if code is None else code}


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


async def test_a_link_and_its_code_sign_the_person_in_on_the_web(web: Web) -> None:
    link = await _link(web)
    response = await web.browser.post("/api/login/link", json=_posted(link), headers=FROM_AVA)
    me = (await web.browser.get("/api/me")).json()
    assert response.status_code == 200
    assert me["signed_in"] is True


async def test_a_link_without_its_code_signs_nobody_in(web: Web) -> None:
    link = await _link(web)
    response = await web.browser.post(
        "/api/login/link", json=_posted(link, _wrong(link.code)), headers=FROM_AVA
    )
    me = (await web.browser.get("/api/me")).json()
    assert (response.status_code, response.json()["tries_left"]) == (401, 4)
    assert me["signed_in"] is False


async def test_five_wrong_codes_kill_the_link(web: Web) -> None:
    link = await _link(web)
    for _ in range(5):
        await web.browser.post(
            "/api/login/link", json=_posted(link, _wrong(link.code)), headers=FROM_AVA
        )
    right = await web.browser.post("/api/login/link", json=_posted(link), headers=FROM_AVA)
    assert right.status_code == 410


async def test_a_link_works_only_once(web: Web) -> None:
    link = await _link(web)
    await web.browser.post("/api/login/link", json=_posted(link), headers=FROM_AVA)
    again = await web.browser.post("/api/login/link", json=_posted(link), headers=FROM_AVA)
    assert again.status_code == 410
    assert "send /web" in again.json()["detail"]


async def test_a_link_must_be_posted_from_ava_s_page(web: Web) -> None:
    link = await _link(web)
    response = await web.browser.post("/api/login/link", json=_posted(link))
    assert response.status_code == 403


async def test_a_link_expires_after_five_minutes(databases: Databases) -> None:
    now = datetime.now(UTC)
    async with databases.app.begin() as connection:
        person = TelegramPerson(PERSON_ID, "Tester", "tester")
        user_id = (await register_telegram_user(connection, person, now)).user_id
        link = await create_signin_token(connection, user_id, now)
    late = now + SIGNIN_LIFETIME + timedelta(seconds=1)
    assert SIGNIN_LIFETIME == timedelta(minutes=5)
    async with databases.app.begin() as connection:
        assert await redeem_signin_token(connection, link.token, link.code, late) is None
    async with databases.app.begin() as connection:
        found = await redeem_signin_token(connection, link.token, link.code, now)
    assert found is not None and not isinstance(found, WrongCode)  # it was still unused


async def test_a_new_link_stops_the_older_one(web: Web) -> None:
    first = await _link(web)
    second = await _link(web)
    old = await web.browser.post("/api/login/link", json=_posted(first), headers=FROM_AVA)
    new = await web.browser.post("/api/login/link", json=_posted(second), headers=FROM_AVA)
    assert (old.status_code, new.status_code) == (410, 200)


async def test_ava_makes_no_link_for_someone_without_telegram(web: Web) -> None:
    response = await web.ava.post(
        "/v1/people/00000000-0000-4000-8000-000000000000/signin-links",
        headers={"X-Caller-Key": CALLER_KEY},
    )
    assert response.status_code == 404


async def test_only_the_caller_key_holder_may_make_or_spend_links(web: Web) -> None:
    user_id = await _user_id(web)
    made = await web.ava.post(f"/v1/people/{user_id}/signin-links")
    spent = await web.ava.post(
        "/v1/signin-links/redeem", json={"token": "x" * 32, "code": "123456"}
    )
    assert (made.status_code, spent.status_code) == (401, 401)


async def test_signing_in_with_a_link_sends_the_sign_in_notice(web: Web) -> None:
    link = await _link(web)
    await web.browser.post("/api/login/link", json=_posted(link), headers=FROM_AVA)
    assert [told[0] for told in web.told_with_buttons] == [PERSON_ID]


async def test_a_link_signs_in_as_its_person_over_another_session(web: Web) -> None:
    """Bug 118: a browser already signed in as someone else ends up signed in as the link's
    person, with a fresh session; the page shows the link's code page while signed in."""
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    first = await client.person(4343, "Other", "other", accepting=Accepting(CURRENT_VERSION))
    assert first.user_id is not None
    first_link = await client.signin_link(first.user_id)
    await web.browser.post("/api/login/link", json=_posted(first_link), headers=FROM_AVA)
    before = (await web.browser.get("/api/me")).json()
    response = await web.browser.post(
        "/api/login/link", json=_posted(await _link(web)), headers=FROM_AVA
    )
    after = (await web.browser.get("/api/me")).json()
    assert response.status_code == 200
    assert (before["username"], after["username"]) == ("other", "tester")
    assert after["csrf_token"] != before["csrf_token"]
