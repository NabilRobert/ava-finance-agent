"""Only the admin (AVA_ADMIN_TELEGRAM_ID) reaches the admin console (D23): anyone else, even
one who just made a business, gets 403 on every admin route and can't approve it or Block."""

import uuid
from collections.abc import AsyncGenerator, Mapping
from pathlib import Path

import pytest

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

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


async def _signed_in(web: Web) -> str:
    """Signs the person in (let in at once, D78); returns their Ava user id."""
    await web.sign_in(PERSON_ID)
    found = await web.ava.get(f"/v1/people/telegram/{PERSON_ID}", headers=headers())
    return str(found.json()["user_id"])


async def _post_as(web: Web, path: str, body: Mapping[str, bool | str] | None = None) -> int:
    response = await web.browser.post(path, json=body, headers=web.change_headers())
    return response.status_code


async def test_a_signed_in_person_gets_403_on_every_admin_route(web: Web) -> None:
    user_id = await _signed_in(web)
    business_id = uuid.uuid4()  # refused before Ava is asked, so no business need exist
    is_admin = (await web.browser.get("/api/me")).json()["is_admin"]
    approve = {"approve": True}
    statuses = [
        await _post_as(web, "/api/businesses", {"name": "Warung"}),  # D105
        (await web.browser.get("/api/admin/approvals")).status_code,
        (await web.browser.get("/api/admin/activity")).status_code,
        (await web.browser.get("/api/admin/activity/history")).status_code,
        (await web.browser.get("/api/admin/people")).status_code,
        (await web.browser.get("/api/admin/blocked-list")).status_code,
        (
            await web.browser.post(
                "/api/admin/blocked-list/removals",
                json={"identifier": "123"},
                headers=web.change_headers(),
            )
        ).status_code,
        await _post_as(web, f"/api/admin/approvals/businesses/{business_id}", approve),
        await _post_as(web, f"/api/admin/people/{user_id}/block"),
        await _post_as(web, f"/api/admin/people/{user_id}/unblock"),
        await _post_as(web, f"/api/admin/people/{user_id}/deletion"),
        (
            await web.browser.delete(
                f"/api/admin/people/{user_id}/deletion", headers=web.change_headers()
            )
        ).status_code,
    ]
    assert is_admin is False
    assert statuses == [FORBIDDEN] * len(statuses)
    assert (await web.browser.get("/api/businesses")).json()["businesses"] == []


async def test_the_admin_blocks_someone_and_their_session_ends(web: Web, admin: Web) -> None:
    user_id = await _signed_in(web)
    blocked = await _post_as(admin, f"/api/admin/people/{user_id}/block")
    after = await web.browser.get("/api/entries")
    assert (blocked, after.status_code) == (200, 401)


async def test_the_admin_unblocks_someone_from_the_console(web: Web, admin: Web) -> None:
    user_id = await _signed_in(web)
    await _post_as(admin, f"/api/admin/people/{user_id}/block")
    unblocked = await _post_as(admin, f"/api/admin/people/{user_id}/unblock")
    listed = (await admin.browser.get("/api/admin/people")).json()["people"]
    [shown] = [person for person in listed if person["user_id"] == user_id]
    assert (unblocked, shown["status"], shown["delete_after"]) == (200, "approved", None)


async def test_the_console_refuses_the_admins_own_account(admin: Web) -> None:
    found = await admin.ava.get(f"/v1/people/telegram/{ADMIN_TELEGRAM_ID}", headers=headers())
    own_id = found.json()["user_id"]
    statuses = [
        await _post_as(admin, f"/api/admin/people/{own_id}/{action}")
        for action in ("block", "unblock", "deletion")
    ]
    assert statuses == [409, 409, 409]


async def test_the_console_counts_the_blocked_list_and_removes_by_id(admin: Web) -> None:
    counted = await admin.browser.get("/api/admin/blocked-list")
    removed = await admin.browser.post(
        "/api/admin/blocked-list/removals",
        json={"identifier": "+62 812 0000 0000"},
        headers=admin.change_headers(),
    )
    assert (counted.json(), removed.json()) == ({"count": 0}, {"removed": 0})
