"""The web's category routes (D60), end to end through Yosan: a signed-in person adds,
renames and deletes their own, and a write needs the change header like any other."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, sign_in_approved, web_for

PERSON_ID = 4242
KOPI = {"name": "kopi susu", "direction": "spending", "colour": "gold", "icon": "coffee"}


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


@pytest.fixture
async def signed_in(web: Web) -> Web:
    async with web_for(web.ava) as admin:
        await admin.sign_in(ADMIN_TELEGRAM_ID)
        await sign_in_approved(web, admin, PERSON_ID)
    return web


async def test_a_person_adds_renames_and_deletes_their_own(signed_in: Web) -> None:
    web = signed_in
    added = await web.browser.post("/api/categories", json=KOPI, headers=web.change_headers())
    category_id = added.json()["category"]["category_id"]
    renamed = await web.browser.patch(
        f"/api/categories/{category_id}", json={"name": "ngopi"}, headers=web.change_headers()
    )
    listed = (await web.browser.get("/api/categories")).json()
    deleted = await web.browser.delete(
        f"/api/categories/{category_id}", params={"move_to": "Makan"}, headers=web.change_headers()
    )
    assert added.json()["category"]["name"] == "Kopi Susu"
    assert renamed.json()["category"]["name"] == "Ngopi"
    assert [each["name"] for each in listed["custom"]] == ["Ngopi"]
    assert deleted.json() == {"status": "deleted", "moved": 0}


async def test_adding_needs_the_change_header(signed_in: Web) -> None:
    refused = await signed_in.browser.post("/api/categories", json=KOPI)
    assert refused.status_code == 403
