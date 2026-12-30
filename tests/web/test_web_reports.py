"""'Laporkan / Usulkan' on the web and the admin's inbox (src/web/routes/reports.py, D98):
the form keeps a report with the page it came from, only the admin reads the inbox, and a
reply, fixed or in the admin's own words (D159), reaches the person on Telegram, the admin's
own report included."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import TypedDict

import httpx
import pytest

from bot.report_lines import EN, reply_notice

from ..conftest import Databases
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

SOMEONE_TELEGRAM_ID = 555000333
OWN_REPLY = "Hi! *Fixed* <b>today</b>.\n\nOpen the page again, please."
REPORT = {"kind": "bug", "text": "The summary chart is blank", "page": "/summary"}


@pytest.fixture
async def pair(databases: Databases, tmp_path: Path) -> AsyncGenerator[tuple[Web, Web]]:
    """The admin's console and someone else's browser, with reports switched on."""
    async with (
        ava_http(databases, tmp_path, is_reports_on=True) as ava,
        web_for(ava, is_reports_on=True) as console,
        web_for(ava, is_reports_on=True) as someone,
    ):
        await console.sign_in(ADMIN_TELEGRAM_ID)
        await someone.sign_in(SOMEONE_TELEGRAM_ID)
        yield console, someone


async def _sent(someone: Web) -> str:
    sent = await someone.browser.post("/api/reports", json=REPORT, headers=someone.change_headers())
    assert sent.status_code == 201, sent.text
    return str(sent.json()["report_id"])


async def _reference_of(console: Web, report_id: str) -> str:
    [report] = [
        each for each in (await _inbox(console))["reports"] if each["report_id"] == report_id
    ]
    return str(report["reference"])


async def _reply(console: Web, report_id: str, typed: str) -> httpx.Response:
    """The admin answers in their own words."""
    return await console.browser.post(
        f"/api/admin/reports/{report_id}/reply",
        json={"reply": "custom", "reason": typed},
        headers=console.change_headers(),
    )


class InboxJson(TypedDict):
    """The fields these tests read from the inbox (InboxResponse in ava/api/report_models.py)."""

    reports: list[dict[str, str | None]]
    new_count: int


async def _inbox(console: Web) -> InboxJson:
    listed = await console.browser.get("/api/admin/reports")
    assert listed.status_code == 200, listed.text
    return listed.json()


async def test_a_report_from_the_web_reaches_the_inbox_with_its_page(
    pair: tuple[Web, Web],
) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    inbox = await _inbox(console)
    [report] = inbox["reports"]
    assert report["report_id"] == report_id
    assert (report["channel"], report["page"], report["status"]) == ("web", "/summary", "new")
    assert inbox["new_count"] == 1


async def test_a_report_without_the_csrf_token_is_refused(pair: tuple[Web, Web]) -> None:
    _, someone = pair
    refused = await someone.browser.post("/api/reports", json=REPORT)
    assert refused.status_code == 403


async def test_only_the_admin_reads_the_inbox(pair: tuple[Web, Web]) -> None:
    _, someone = pair
    refused = await someone.browser.get("/api/admin/reports")
    assert refused.status_code == 403


async def test_the_admin_marks_it_seen_with_a_note(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    changed = await console.browser.patch(
        f"/api/admin/reports/{report_id}",
        json={"status": "seen", "note": "check the chart query"},
        headers=console.change_headers(),
    )
    assert changed.status_code == 200, changed.text
    [report] = (await _inbox(console))["reports"]
    assert (report["status"], report["note"]) == ("seen", "check the chart query")


async def test_a_fixed_reply_reaches_the_person_on_telegram(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    replied = await console.browser.post(
        f"/api/admin/reports/{report_id}/reply",
        json={"reply": "fixed"},
        headers=console.change_headers(),
    )
    assert replied.status_code == 200, replied.text
    reference = await _reference_of(console, report_id)
    told = reply_notice(EN, reference, "bug", "fixed", None)
    assert console.told == [(SOMEONE_TELEGRAM_ID, told)]


async def test_a_second_reply_is_refused_and_tells_no_one(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    path = f"/api/admin/reports/{report_id}/reply"
    await console.browser.post(path, json={"reply": "fixed"}, headers=console.change_headers())
    again = await console.browser.post(
        path, json={"reply": "fixed"}, headers=console.change_headers()
    )
    assert again.status_code == 409
    assert len(console.told) == 1


async def test_the_admin_s_own_words_reach_the_person_as_typed(pair: tuple[Web, Web]) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    replied = await _reply(console, report_id, f"  {OWN_REPLY}\n")
    assert replied.status_code == 200, replied.text
    reference = await _reference_of(console, report_id)
    told = f"💬 About your problem report #{reference}:\n{OWN_REPLY}"
    assert console.told == [(SOMEONE_TELEGRAM_ID, told)]


@pytest.mark.parametrize("typed", ["", "  \n ", "a" * 501, "Card 4111 1111 1111 1111"])
async def test_an_own_reply_that_is_empty_too_long_or_a_card_number_tells_no_one(
    pair: tuple[Web, Web], typed: str
) -> None:
    console, someone = pair
    report_id = await _sent(someone)
    refused = await _reply(console, report_id, typed)
    assert refused.status_code == 422
    assert console.told == []
    assert (await _inbox(console))["reports"][0]["reply"] is None


async def test_the_admin_s_own_report_gets_its_reply_too(pair: tuple[Web, Web]) -> None:
    console, _ = pair
    report_id = await _sent(console)
    await _reply(console, report_id, OWN_REPLY)
    [(told_id, text)] = console.told
    assert told_id == ADMIN_TELEGRAM_ID
    assert text.endswith(OWN_REPLY)


async def test_me_says_whether_reports_are_on(pair: tuple[Web, Web]) -> None:
    _, someone = pair
    me = await someone.browser.get("/api/me")
    assert me.json()["reports"] is True


async def test_with_reports_off_the_routes_answer_404(databases: Databases, tmp_path: Path) -> None:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as web:
        await web.sign_in(ADMIN_TELEGRAM_ID)
        sent = await web.browser.post("/api/reports", json=REPORT, headers=web.change_headers())
        listed = await web.browser.get("/api/admin/reports")
        me = await web.browser.get("/api/me")
    assert (sent.status_code, listed.status_code) == (404, 404)
    assert me.json()["reports"] is False


async def test_the_web_s_own_switch_hides_reports_even_when_yosan_s_is_on(
    databases: Databases, tmp_path: Path
) -> None:
    async with ava_http(databases, tmp_path, is_reports_on=True) as ava, web_for(ava) as web:
        await web.sign_in(SOMEONE_TELEGRAM_ID)
        sent = await web.browser.post("/api/reports", json=REPORT, headers=web.change_headers())
    assert sent.status_code == 404
