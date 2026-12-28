"""The bell's routes on the web back end (D142): they pass the signed-in person's own bell to
Ava and back, mark seen only with the change check, and answer 404 while plans are off."""

from datetime import UTC, datetime
from pathlib import Path

from ava.bell.kinds import NoticeKind
from ava.bell.person_notices import add_notice
from ava.payments.setup import PaymentsSetup

from ..conftest import Databases
from ..support.plan_web import plan_page

OK = 200
FORBIDDEN = 403
NOT_FOUND = 404


async def test_the_web_shows_the_signed_in_persons_own_bell(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        async with databases.app.begin() as connection:
            values = {"plan": "pribadi", "ends_on": "2027-01-31"}
            await add_notice(connection, page.payer.user_id, NoticeKind.PLAN_ENDS_SOON, values)
        shown = await page.web.browser.get("/api/bell")
    assert shown.status_code == OK
    assert shown.json()["unread"] == 1
    assert shown.json()["notices"][0]["values"] == {"plan": "pribadi", "ends_on": "2027-01-31"}


async def test_opening_the_panel_on_the_web_clears_what_it_showed(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        async with databases.app.begin() as connection:
            await add_notice(connection, page.payer.user_id, NoticeKind.PLAN_ENDED, {})
        newest = (await page.web.browser.get("/api/bell")).json()["notices"][0]["created_at"]
        marked = await page.post("/api/bell/seen", {"up_to": newest})
        shown = await page.web.browser.get("/api/bell")
    assert (marked.status_code, marked.json()) == (OK, {"status": "seen"})
    assert shown.json()["unread"] == 0


async def test_seen_without_the_change_check_is_refused(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path) as page:
        body = {"up_to": datetime.now(UTC).isoformat()}
        refused = await page.web.browser.post("/api/bell/seen", json=body)
    assert refused.status_code == FORBIDDEN


async def test_the_bell_answers_404_on_the_web_while_plans_are_off(
    databases: Databases, tmp_path: Path
) -> None:
    async with plan_page(databases, tmp_path, PaymentsSetup()) as page:
        shown = await page.web.browser.get("/api/bell")
        marked = await page.post("/api/bell/seen", {"up_to": datetime.now(UTC).isoformat()})
    assert (shown.status_code, marked.status_code) == (NOT_FOUND, NOT_FOUND)
