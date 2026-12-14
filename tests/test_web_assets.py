"""The web's Assets routes (slice A3), end to end through Yosan: a signed-in person switches
assets on from the web, adds a holding, sees it in the worth and the history, fixes it in
the drawer, and asks for the deletion; a write needs the change header like any other."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.holding_api import GOLD
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, sign_in_approved, web_for

PERSON_ID = 4343


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


@pytest.fixture
async def switched_on(web: Web) -> Web:
    async with web_for(web.ava) as admin:
        await admin.sign_in(ADMIN_TELEGRAM_ID)
        await sign_in_approved(web, admin, PERSON_ID)
    notice = (await web.browser.get("/api/assets/notice", params={"language": "en"})).json()
    await web.browser.post(
        "/api/assets",
        json={"is_on": True, "notice_version": notice["version"]},
        headers=web.change_headers(),
    )
    return web


async def test_switching_on_from_the_web_is_recorded_as_the_webs(switched_on: Web) -> None:
    choice = (await switched_on.browser.get("/api/assets")).json()
    assert (choice["is_on"], choice["channel"]) == (True, "web")


async def test_an_added_holding_shows_in_the_worth_and_the_history(switched_on: Web) -> None:
    web = switched_on
    added = await web.browser.post("/api/assets/holdings", json=GOLD, headers=web.change_headers())
    holding_id = added.json()["holding_id"]
    detail = (await web.browser.get(f"/api/assets/holdings/{holding_id}")).json()
    worth = (await web.browser.get("/api/assets/worth")).json()
    history = (await web.browser.get("/api/assets/history")).json()
    assert added.status_code == 201
    assert detail["amounts"][0]["amount_minor"] == GOLD["amount_minor"]
    assert [line["holding_id"] for line in worth["lines"]] == [holding_id]
    assert len(history["points"]) == 1  # added today: today is the only point


async def test_the_drawer_adds_and_fixes_rows_and_closes_through_yosan(switched_on: Web) -> None:
    web = switched_on
    added = await web.browser.post("/api/assets/holdings", json=GOLD, headers=web.change_headers())
    detail = added.json()
    path = f"/api/assets/holdings/{detail['holding_id']}"
    first_row = detail["amounts"][0]["amount_id"]
    await web.browser.post(
        f"{path}/amounts", json={"amount_minor": 12_000}, headers=web.change_headers()
    )
    fixed = await web.browser.patch(
        f"{path}/amounts/{first_row}", json={"amount_minor": 9_000}, headers=web.change_headers()
    )
    closed = await web.browser.post(
        f"{path}/close", json={"closed_on": detail["added_on"]}, headers=web.change_headers()
    )
    assert [row["amount_minor"] for row in fixed.json()["amounts"]] == [12_000, 9_000]
    assert closed.json()["closed_on"] == detail["added_on"]


async def test_yosans_refusal_comes_back_as_it_is(switched_on: Web) -> None:
    web = switched_on
    rated = await web.browser.post(
        "/api/assets/holdings", json={**GOLD, "yearly_rate_bps": 800}, headers=web.change_headers()
    )
    assert (rated.status_code, rated.json()["detail"]) == (422, "rate_on_a_priced_holding")


async def test_asking_for_the_deletion_switches_assets_off_from_the_web(switched_on: Web) -> None:
    web = switched_on
    asked = await web.browser.post("/api/assets/deletion", headers=web.change_headers())
    choice = (await web.browser.get("/api/assets")).json()
    undone = await web.browser.delete("/api/assets/deletion", headers=web.change_headers())
    assert asked.json()["delete_on"] is not None
    assert (choice["is_on"], choice["channel"]) == (False, "web")
    assert undone.json() == {"cancelled": True}


async def test_adding_needs_the_change_header(switched_on: Web) -> None:
    refused = await switched_on.browser.post("/api/assets/holdings", json=GOLD)
    assert refused.status_code == 403
