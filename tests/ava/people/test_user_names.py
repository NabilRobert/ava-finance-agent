"""Each person's Telegram name and @username (D36): kept to show back to them, kept current,
forgotten when they're declined, and shown on a sign-in link without spending it."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ava.agreement import CURRENT_VERSION
from ava.people.approvals import block_person
from ava_client import Accepting, AvaClient

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY
from ...support.web_harness import Web, ava_http, web_for

TELEGRAM_ID = 777001
FROM_AVA = {"X-Requested-With": "ava"}


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _found(web: Web) -> dict[str, object]:
    response = await web.ava.get(
        f"/v1/people/telegram/{TELEGRAM_ID}", headers={"X-Caller-Key": CALLER_KEY}
    )
    return response.json()


async def test_the_name_telegram_gives_is_kept_and_kept_current(web: Web) -> None:
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    await client.person(
        TELEGRAM_ID, "Rina Wulandari", "rinawu", accepting=Accepting(CURRENT_VERSION)
    )  # D35
    first = await _found(web)
    await client.person(TELEGRAM_ID, "Rina W.", "rina_w")
    renamed = await _found(web)
    assert (first["display_name"], first["username"]) == ("Rina Wulandari", "rinawu")
    assert (renamed["display_name"], renamed["username"]) == ("Rina W.", "rina_w")


async def test_a_declined_person_keeps_no_name(web: Web, databases: Databases) -> None:
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    person = await client.person(
        TELEGRAM_ID, "Rina Wulandari", "rinawu", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    async with databases.app.begin() as connection:
        await block_person(connection, uuid.UUID(person.user_id), datetime.now(UTC))
    await client.person(TELEGRAM_ID, "Rina Wulandari", "rinawu")  # writes to the bot again
    found = await _found(web)
    assert (found["status"], found["display_name"], found["username"]) == ("declined", None, None)


async def test_a_link_shows_whose_it_is_without_spending_it(web: Web) -> None:
    client = AvaClient(web.ava, CALLER_KEY, "telegram")
    person = await client.person(
        TELEGRAM_ID, "Rina Wulandari", "rinawu", accepting=Accepting(CURRENT_VERSION)
    )
    assert person.user_id is not None
    link = await client.signin_link(person.user_id)
    token = {"token": link.token}
    preview = await web.browser.post("/api/login/link/preview", json=token, headers=FROM_AVA)
    signed_in = await web.browser.post(
        "/api/login/link", json={**token, "code": link.code}, headers=FROM_AVA
    )
    spent = await web.browser.post("/api/login/link/preview", json=token, headers=FROM_AVA)
    assert preview.json() == {
        "display_name": "Rina Wulandari",
        "username": "rinawu",
        "tries_left": 5,
        "code_digits": 6,
        "minutes": 5,
    }
    assert signed_in.status_code == 200  # previewing spent nothing
    assert spent.status_code == 410


async def test_the_web_knows_the_signed_in_persons_name(web: Web) -> None:
    await web.sign_in(TELEGRAM_ID)
    me = (await web.browser.get("/api/me")).json()
    assert (me["display_name"], me["username"]) == ("Tester", f"tester{TELEGRAM_ID}")
