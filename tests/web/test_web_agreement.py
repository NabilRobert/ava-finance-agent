"""The agreement on the web (D35): a verified login waits in the cookie until the person accepts."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Table, func, select

from ava.agreement import CURRENT_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.people.approvals import TelegramPerson, register_telegram_user
from ava_client import Accepting, AvaClient

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY
from ..support.web_harness import Web, ava_http, web_for

PERSON_ID = 888


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(table)) or 0)


async def _me(web: Web) -> dict[str, object]:
    return (await web.browser.get("/api/me")).json()


async def test_signing_in_keeps_nothing_until_the_newcomer_accepts(
    web: Web, databases: Databases
) -> None:
    signed_in = await web.sign_in(PERSON_ID, accept=False)
    me = await _me(web)
    entries = await web.browser.get("/api/entries")
    assert signed_in["status"] == "unregistered"
    assert (me["signed_in"], me["status"], me["needs_agreement"]) == (True, "unregistered", True)
    assert me["display_name"] == "Tester"  # from the cookie, not from Ava
    assert entries.status_code == 401
    assert await _count(databases, users) == 0
    assert web.notices == []


async def test_accepting_registers_the_newcomer_and_tells_the_admin_once(
    web: Web, databases: Databases
) -> None:
    await web.sign_in(PERSON_ID, accept=False)
    accepted = await web.accept_agreement()
    me = await _me(web)
    assert accepted.json() == {"status": "approved"}
    assert (me["status"], me["needs_agreement"]) == ("approved", False)
    assert len(web.notices) == 1
    async with databases.owner.connect() as connection:
        channel = await connection.scalar(select(agreement_acceptances.c.channel))
    assert channel == "web"


async def test_accepting_needs_the_csrf_token(web: Web, databases: Databases) -> None:
    await web.sign_in(PERSON_ID, accept=False)
    response = await web.browser.post("/api/agreement", json={"version": CURRENT_VERSION})
    assert response.status_code == 403
    assert await _count(databases, users) == 0


async def test_accepting_a_version_that_was_never_shown_is_refused(
    web: Web, databases: Databases
) -> None:
    await web.sign_in(PERSON_ID, accept=False)
    response = await web.accept_agreement(version=CURRENT_VERSION + 1)
    assert response.status_code == 409
    assert await _count(databases, users) == 0


async def test_a_newcomer_who_declines_signs_out_and_leaves_nothing(
    web: Web, databases: Databases
) -> None:
    await web.sign_in(PERSON_ID, accept=False)
    response = await web.browser.post("/api/logout", headers=web.change_headers())
    assert response.json() == {"status": "signed_out"}
    assert (await _me(web))["signed_in"] is False
    assert await _count(databases, users) == 0


async def test_someone_from_before_accepts_and_keeps_their_name(
    web: Web, databases: Databases
) -> None:
    async with databases.app.begin() as connection:
        person = TelegramPerson(PERSON_ID, "Rina Wulandari", "rinawu")
        await register_telegram_user(connection, person, datetime.now(UTC))
    signed_in = await web.sign_in(PERSON_ID, accept=False)
    refused = await web.browser.get("/api/entries")
    accepted = await web.accept_agreement()
    listed = await web.browser.get("/api/entries")
    assert signed_in["status"] == "approved"
    assert (refused.status_code, refused.json()["reason"]) == (403, "agreement_needed")
    assert accepted.json()["needs_agreement"] is False
    assert listed.status_code == 200
    assert web.notices == []  # not a newcomer


async def test_accepting_on_the_bot_counts_on_the_web(web: Web) -> None:
    await web.sign_in(PERSON_ID, accept=False)
    bot_client = AvaClient(web.ava, CALLER_KEY, "telegram")
    await bot_client.person(PERSON_ID, "Tester", "tester888", accepting=Accepting(CURRENT_VERSION))
    me = await _me(web)
    assert (me["status"], me["needs_agreement"]) == ("approved", False)


async def test_accepting_in_two_places_tells_the_admin_once(web: Web) -> None:
    """The bot already told the admin; a second tap on a web page left open says nothing."""
    await web.sign_in(PERSON_ID, accept=False)
    bot_client = AvaClient(web.ava, CALLER_KEY, "telegram")
    await bot_client.person(PERSON_ID, "Tester", "tester888", accepting=Accepting(CURRENT_VERSION))
    accepted = await web.accept_agreement()
    assert accepted.json() == {"status": "approved"}
    assert web.notices == []  # the bot's own notice goes through the bot, not this web app


async def test_the_agreement_is_public(web: Web) -> None:
    english = await web.browser.get("/api/agreement", params={"language": "en"})
    unknown = await web.browser.get("/api/agreement", params={"language": "fr"})
    assert english.status_code == 200
    assert english.json()["text"].startswith("# Yosan's terms and privacy notice")
    assert unknown.status_code == 422
