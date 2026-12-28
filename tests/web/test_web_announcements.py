"""The admin's Pengumuman routes on the web back end (src/web/routes/announcements.py, D142):
the admin writes, previews and publishes through Ava, as themselves; a person who isn't the
admin can't, and nothing changes without the change check."""

from pathlib import Path

from ..conftest import Databases
from ..support.plan_web import plan_page
from ..support.web_harness import ADMIN_TELEGRAM_ID, web_for

OK = 200
FORBIDDEN = 403
LIST = "/api/admin/announcements"
WRITTEN = {"kind": "small", "texts": {"id": {"title": "Fitur baru", "body": "Coba di web."}}}


async def test_the_admin_writes_previews_and_publishes_an_announcement(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page, web_for(page.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        made = await console.browser.post(LIST, json=WRITTEN, headers=console.change_headers())
        path = f"{LIST}/{made.json()['announcement_id']}"
        preview = await console.browser.get(f"{path}/preview")
        updated_at = preview.json()["announcement"]["updated_at"]
        published = await console.browser.post(
            f"{path}/publish", json={"updated_at": updated_at}, headers=console.change_headers()
        )
        bell = await page.web.browser.get("/api/bell")
    assert (made.status_code, published.json()["state"]) == (201, "live")
    assert [item["texts"]["id"]["title"] for item in bell.json()["announcements"]] == ["Fitur baru"]


async def test_a_draft_deleted_on_the_web_answers_in_json(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page, web_for(page.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        made = await console.browser.post(LIST, json=WRITTEN, headers=console.change_headers())
        path = f"{LIST}/{made.json()['announcement_id']}"
        deleted = await console.browser.delete(path, headers=console.change_headers())
    assert (deleted.status_code, deleted.json()) == (OK, {"status": "deleted"})


async def test_someone_who_isnt_the_admin_cant_list_or_write(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        listed = await page.web.browser.get(LIST)
        written = await page.post(LIST, WRITTEN)
    assert (listed.status_code, written.status_code) == (FORBIDDEN, FORBIDDEN)


async def test_writing_without_the_change_check_is_refused(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page, web_for(page.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        refused = await console.browser.post(LIST, json=WRITTEN)
    assert refused.status_code == FORBIDDEN
