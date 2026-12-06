"""Yen through the web back end (D39): the home currency on /api/me, changing it, the form."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import Databases
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

PERSON_ID = 4242


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


async def _approved(web: Web) -> None:
    """Signs the person in, then has the admin approve them from a second browser."""
    await web.sign_in(PERSON_ID)
    async with web_for(web.ava) as admin:
        await admin.sign_in(ADMIN_TELEGRAM_ID)
        waiting = (await admin.browser.get("/api/admin/approvals")).json()
        for person in waiting["users"]:
            await admin.browser.post(
                f"/api/admin/approvals/users/{person['user_id']}",
                json={"approve": True},
                headers=admin.change_headers(),
            )


async def _choose(web: Web, currency: str) -> dict[str, Any]:
    response = await web.browser.post(
        "/api/home-currency", json={"home_currency": currency}, headers=web.change_headers()
    )
    return response.json()


async def test_me_says_rupiah_until_the_person_picks_yen(web: Web) -> None:
    await _approved(web)
    before = (await web.browser.get("/api/me")).json()["home_currency"]
    await _choose(web, "JPY")
    after = (await web.browser.get("/api/me")).json()["home_currency"]
    assert (before, after) == ("IDR", "JPY")


async def test_changing_the_home_currency_needs_the_csrf_token(web: Web) -> None:
    await _approved(web)
    response = await web.browser.post("/api/home-currency", json={"home_currency": "JPY"})
    assert response.is_client_error


async def test_a_form_entry_in_yen_is_drafted_in_yen(web: Web) -> None:
    await _approved(web)
    form = {
        "transaction_name": "Ramen",
        "amount_minor": 1200,
        "occurred_on": "2026-11-20",
        "currency": "JPY",
    }
    draft = await web.browser.post(
        "/api/entries/drafts/form", json=form, headers=web.change_headers()
    )
    assert (draft.json()["amount_minor"], draft.json()["currency"]) == (1200, "JPY")
