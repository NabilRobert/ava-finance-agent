"""Ava's report routes (D98): off means 404; sending is gated and alerts the admin without
the text; the inbox, its changes and replies need the admin's key."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
import pytest

from ava.api.shared import ReportsSetup
from ava.metadata.vocabulary import ApprovalStatus
from ava.reports.vocabulary import REPORTS_PER_DAY

from ...conftest import Databases
from ...support.ava_client import admin_headers, ava_client, headers
from ...support.report_fakes import TEST_VERSION, RecordedAlerts
from ...support.whatsapp_people import ready_person, set_status

VERSION = TEST_VERSION
CARD_NUMBER = "4111 1111 1111 1111"
BUG = {"kind": "bug", "text": "The chart is empty", "channel": "web", "page": "/insights"}


@asynccontextmanager
async def _reports_on(
    databases: Databases, alerts: RecordedAlerts | None = None
) -> AsyncGenerator[httpx.AsyncClient]:
    setup = ReportsSetup(VERSION, alerts or RecordedAlerts())
    async with ava_client(databases.app, reports=setup) as client:
        yield client


async def _send(
    client: httpx.AsyncClient, user_id: uuid.UUID, body: dict[str, str]
) -> httpx.Response:
    return await client.post(f"/v1/people/{user_id}/reports", json=body, headers=headers())


async def test_every_report_route_is_missing_while_reports_are_off(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with ava_client(databases.app) as client:
        sent = await _send(client, user_id, BUG)
        listed = await client.get("/v1/admin/reports", headers=admin_headers())
        replied = await client.post(
            f"/v1/admin/reports/{uuid.uuid4()}/reply",
            json={"reply": "fixed"},
            headers=admin_headers(),
        )
    assert (sent.status_code, listed.status_code, replied.status_code) == (404, 404, 404)


async def test_a_report_is_kept_and_the_admin_is_alerted_without_its_text(
    databases: Databases,
) -> None:
    user_id = await ready_person(databases.app)
    alerts = RecordedAlerts()
    async with _reports_on(databases, alerts) as client:
        sent = await _send(client, user_id, BUG)
        listed = (await client.get("/v1/admin/reports", headers=admin_headers())).json()
    assert sent.status_code == 201
    (report,) = listed["reports"]
    assert (report["page"], report["app_version"], listed["new_count"]) == ("/insights", VERSION, 1)
    fixed = ["fixed", "already_known", "works_as_intended", "need_detail"]
    assert (report["replies"], report["reasoned_replies"]) == ([*fixed, "custom"], ["custom"])
    (alert,) = alerts.sent
    assert "bug report on the web" in alert
    assert "chart" not in alert


async def test_a_pending_person_can_t_send_a_report(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    async with _reports_on(databases) as client:
        sent = await _send(client, user_id, BUG)
    assert sent.status_code == 403


async def test_a_card_number_is_refused_with_its_reason(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        sent = await _send(client, user_id, {**BUG, "text": f"charged twice on {CARD_NUMBER}"})
    assert (sent.status_code, sent.json()) == (422, {"detail": "sensitive_number"})


async def test_a_page_with_a_query_is_refused(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        sent = await _send(client, user_id, {**BUG, "page": "/signin?token=abc"})
    assert sent.status_code == 422


async def test_a_report_over_2000_characters_or_blank_is_refused(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        too_long = await _send(client, user_id, {**BUG, "text": "a" * 2001})
        blank = await _send(client, user_id, {**BUG, "text": "   "})
    assert (too_long.status_code, blank.status_code) == (422, 422)


async def test_the_inbox_needs_the_admin_s_key(databases: Databases) -> None:
    async with _reports_on(databases) as client:
        listed = await client.get("/v1/admin/reports", headers=admin_headers(admin_key=None))
    assert listed.status_code == 401


async def test_the_admin_marks_notes_and_replies_once(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        await _send(client, user_id, BUG)
        (report,) = (await client.get("/v1/admin/reports", headers=admin_headers())).json()[
            "reports"
        ]
        path = f"/v1/admin/reports/{report['report_id']}"
        marked = await client.patch(
            path, json={"status": "seen", "note": "check Safari"}, headers=admin_headers()
        )
        replied = await client.post(
            f"{path}/reply", json={"reply": "fixed"}, headers=admin_headers()
        )
        again = await client.post(f"{path}/reply", json={"reply": "fixed"}, headers=admin_headers())
        done = (await client.get("/v1/admin/reports?status=done", headers=admin_headers())).json()
    assert marked.status_code == 204
    assert replied.json()["telegram_user_id"] is not None
    assert again.status_code == 409
    (closed,) = done["reports"]
    assert (closed["note"], closed["reply"], done["new_count"]) == ("check Safari", "fixed", 0)


async def test_changing_or_answering_an_unknown_report_is_404(databases: Databases) -> None:
    path = f"/v1/admin/reports/{uuid.uuid4()}"
    async with _reports_on(databases) as client:
        marked = await client.patch(path, json={"status": "seen"}, headers=admin_headers())
        replied = await client.post(
            f"{path}/reply", json={"reply": "fixed"}, headers=admin_headers()
        )
    assert (marked.status_code, replied.status_code) == (404, 404)


async def test_the_sixth_report_today_is_429(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        for _ in range(REPORTS_PER_DAY):
            await _send(client, user_id, BUG)
        sixth = await _send(client, user_id, BUG)
    assert (sixth.status_code, sixth.json()) == (429, {"detail": "daily_limit"})


class BrokenAlerts:
    """A Telegram that can't be reached."""

    def send(self, text: str) -> None:
        raise OSError(f"network is unreachable, so {len(text)} characters were not sent")


async def test_a_report_is_kept_when_the_alert_fails(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with ava_client(databases.app, reports=ReportsSetup(VERSION, BrokenAlerts())) as client:
        sent = await _send(client, user_id, BUG)
        listed = (await client.get("/v1/admin/reports", headers=admin_headers())).json()
    assert sent.status_code == 201
    assert listed["new_count"] == 1


# Postgres can't store a NUL, and invisible characters alone reach the person as nothing
# (bugs 259, 260). Each is refused with a 422, never a 500.
UNWRITTEN = ["kosong\u0000", "\u200b", "\u2060 \ufeff"]


async def _reported(client: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    await _send(client, user_id, BUG)
    (report,) = (await client.get("/v1/admin/reports", headers=admin_headers())).json()["reports"]
    return f"/v1/admin/reports/{report['report_id']}"


@pytest.mark.parametrize("text", UNWRITTEN)
async def test_a_report_s_text_with_a_nul_or_nothing_visible_is_refused(
    databases: Databases, text: str
) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        sent = await _send(client, user_id, {**BUG, "text": text})
        from_page = await _send(client, user_id, {**BUG, "page": "/insights\u0000"})
    assert (sent.status_code, from_page.status_code) == (422, 422)


@pytest.mark.parametrize("words", UNWRITTEN)
async def test_an_admin_s_note_or_reply_with_a_nul_or_nothing_visible_is_refused(
    databases: Databases, words: str
) -> None:
    user_id = await ready_person(databases.app)
    async with _reports_on(databases) as client:
        path = await _reported(client, user_id)
        noted = await client.patch(path, json={"note": words}, headers=admin_headers())
        reply = {"reply": "custom", "reason": words}
        replied = await client.post(f"{path}/reply", json=reply, headers=admin_headers())
    assert (noted.status_code, replied.status_code) == (422, 422)
