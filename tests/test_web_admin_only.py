"""Only the admin (AVA_ADMIN_TELEGRAM_ID) reaches the admin console (D23): an approved person,
even one who owns a business, gets 403 on every admin route and can't approve themselves."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from tests.conftest import Databases
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

PERSON_ID = 4242
FORBIDDEN = 403


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


@pytest.fixture
async def admin(web: Web) -> AsyncGenerator[Web]:
    async with web_for(web.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


async def _waiting_ids(admin: Web) -> set[str]:
    waiting = (await admin.browser.get("/api/admin/approvals")).json()
    return {str(person["user_id"]) for person in waiting["users"]}


async def _signed_in_and_approved(web: Web, admin: Web) -> str:
    """Signs the person in and has the admin approve them; returns their Ava user id. The
    admin's own account waits too, so the person is the one who joined the list."""
    before = await _waiting_ids(admin)
    await web.sign_in(PERSON_ID)
    [user_id] = await _waiting_ids(admin) - before
    await admin.browser.post(
        f"/api/admin/approvals/users/{user_id}",
        json={"approve": True},
        headers=admin.change_headers(),
    )
    return user_id


async def _decide(web: Web, path: str) -> int:
    response = await web.browser.post(
        f"/api/admin/approvals/{path}", json={"approve": True}, headers=web.change_headers()
    )
    return response.status_code


async def test_a_signed_in_person_gets_403_on_every_admin_route(web: Web, admin: Web) -> None:
    user_id = await _signed_in_and_approved(web, admin)
    for admins_own_id in await _waiting_ids(admin):  # the admin's account waits too
        await admin.browser.post(
            f"/api/admin/approvals/users/{admins_own_id}",
            json={"approve": True},
            headers=admin.change_headers(),
        )
    made = await admin.browser.post(  # only the admin can create a business, for now
        "/api/businesses", json={"name": "Warung"}, headers=admin.change_headers()
    )
    business_id = made.json()["business_id"]
    is_admin = (await web.browser.get("/api/me")).json()["is_admin"]
    statuses = [
        (await web.browser.get("/api/admin/approvals")).status_code,
        (await web.browser.get("/api/admin/activity")).status_code,
        await _decide(web, f"users/{user_id}"),
        await _decide(web, f"businesses/{business_id}"),
        await _decide(web, f"members/{business_id}/{user_id}"),
    ]
    assert is_admin is False
    assert statuses == [FORBIDDEN] * len(statuses)
    waiting = (await admin.browser.get("/api/admin/approvals")).json()
    assert business_id in {business["business_id"] for business in waiting["businesses"]}
