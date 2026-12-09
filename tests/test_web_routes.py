"""The web's routes end to end: entries, ask, attach, businesses, the admin console (slice 5),
and the Ask thread shared with Telegram (D37)."""

import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
from aiogram import Bot

from ava_client import AvaClient
from bot.app import build_dispatcher
from bot.people import BotContext
from bot.replies import BUSINESS_NOTICE
from tests.ava_client import CALLER_KEY, jpeg
from tests.conftest import Databases
from tests.fake_telegram import FAKE_TOKEN, FakeSession, Person, last_buttons
from tests.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, web_for

PERSON_ID = 4242
OTHER_ID = 5353


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


@pytest.fixture
async def admin(web: Web) -> AsyncGenerator[Web]:
    """A second browser, signed in as the admin, on the same Ava."""
    async with web_for(web.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


async def _approve_everyone(admin: Web) -> None:
    waiting = (await admin.browser.get("/api/admin/approvals")).json()
    paths = [f"users/{person['user_id']}" for person in waiting["users"]]
    paths += [f"businesses/{business['business_id']}" for business in waiting["businesses"]]
    paths += [f"members/{m['business_id']}/{m['user_id']}" for m in waiting["members"]]
    for path in paths:
        response = await admin.browser.post(
            f"/api/admin/approvals/{path}", json={"approve": True}, headers=admin.change_headers()
        )
        assert response.status_code == 200


async def _signed_in_and_approved(web: Web, admin: Web, telegram_id: int = PERSON_ID) -> None:
    await web.sign_in(telegram_id)
    await _approve_everyone(admin)


async def _save_by_form(web: Web, name: str = "Sewa", amount: int = 500_000) -> dict[str, Any]:
    form = {"transaction_name": name, "amount_minor": amount, "occurred_on": "2026-11-20"}
    draft = await web.browser.post(
        "/api/entries/drafts/form", json=form, headers=web.change_headers()
    )
    saved = await web.browser.post(
        f"/api/entries/drafts/{draft.json()['draft_id']}/confirm",
        json={},
        headers=web.change_headers(),
    )
    return saved.json()


async def test_only_the_admin_can_open_the_console(web: Web, admin: Web) -> None:
    await web.sign_in(PERSON_ID)
    refused = await web.browser.get("/api/admin/approvals")
    allowed = await admin.browser.get("/api/admin/approvals")
    assert refused.status_code == 403
    assert allowed.status_code == 200
    assert (await admin.browser.get("/api/me")).json()["is_admin"] is True


async def test_an_approved_person_saves_a_message_entry(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    draft = await web.browser.post(
        "/api/entries/drafts", json={"text": "kopi 35rb"}, headers=web.change_headers()
    )
    assert draft.json()["amount_minor"] == 35_000
    saved = await web.browser.post(
        f"/api/entries/drafts/{draft.json()['draft_id']}/confirm",
        json={},
        headers=web.change_headers(),
    )
    listed = (await web.browser.get("/api/entries")).json()
    assert saved.json()["status"] == "saved"
    assert [entry["transaction_name"] for entry in listed["entries"]] == ["kopi"]


async def test_one_person_sees_the_same_entries_on_the_bot_and_the_web(
    web: Web, admin: Web
) -> None:
    session = FakeSession()
    context = BotContext(AvaClient(web.ava, CALLER_KEY), admin_telegram_id=ADMIN_TELEGRAM_ID)
    on_telegram = Person(
        build_dispatcher(context), Bot(FAKE_TOKEN, session=session), PERSON_ID, "T"
    )
    await on_telegram.say("/start")
    await on_telegram.tap(last_buttons(session)[0])  # accepts the agreement (D35)
    await _approve_everyone(admin)
    await on_telegram.say("bakso 20rb")
    await on_telegram.tap(last_buttons(session)[0])
    await web.sign_in(PERSON_ID)
    listed = (await web.browser.get("/api/entries")).json()
    assert [(e["transaction_name"], e["amount_minor"]) for e in listed["entries"]] == [
        ("bakso", 20_000)
    ]


async def test_the_chart_gets_sums_per_month(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await _save_by_form(web, amount=500_000)
    months = (await web.browser.get("/api/entries/monthly", params={"months": 24})).json()
    assert {
        "month": "2026-11",
        "direction": "spending",
        "currency": "IDR",
        "total_minor": 500_000,
    } in months["months"]


async def test_a_question_streams_its_answer(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await _save_by_form(web)
    response = await web.browser.post(
        "/api/questions", json={"question": "berapa sewa?"}, headers=web.change_headers()
    )
    events = [json.loads(line) for line in response.text.splitlines() if line]
    texts = "".join(str(event.get("text", "")) for event in events)
    assert "You have 1 entries." in texts
    assert events[-1]["type"] == "done"


async def test_a_file_is_attached_to_an_entry(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    entry = await _save_by_form(web)
    response = await web.browser.post(
        "/api/attachments",
        data={"entry": json.dumps(entry)},
        files={"file": ("receipt.jpg", jpeg(800, 600), "image/jpeg")},
        headers=web.change_headers(),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "attached"


async def test_a_saved_entry_is_changed_then_deleted(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    entry = await _save_by_form(web, name="Sewa")
    path = f"/api/entries/{entry['entry_id']}"
    changed = await web.browser.patch(
        path, json={"category": "Tagihan", "amount_minor": 450_000}, headers=web.change_headers()
    )
    unprotected = await web.browser.delete(path)  # no CSRF token
    deleted = await web.browser.delete(path, headers=web.change_headers())
    listed = (await web.browser.get("/api/entries")).json()
    assert changed.json()["entry"]["category"] == "Tagihan"
    assert (unprotected.status_code, deleted.status_code) == (403, 200)
    assert listed["entries"] == []


async def test_a_receipt_opens_in_the_page_and_is_deleted(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    entry = await _save_by_form(web)
    await web.browser.post(
        "/api/attachments",
        data={"entry": json.dumps(entry)},
        files={"file": ("receipt.jpg", jpeg(800, 600), "image/jpeg")},
        headers=web.change_headers(),
    )
    listed = (await web.browser.get("/api/entries")).json()
    path = f"/api/attachments/{listed['entries'][0]['receipts'][0]['attachment_id']}"
    opened = await web.browser.get(path)
    downloaded = await web.browser.get(path, params={"download": "true"})
    deleted = await web.browser.delete(path, headers=web.change_headers())
    gone = await web.browser.get(path)
    assert (opened.headers["content-type"], opened.content[8:12]) == ("image/webp", b"WEBP")
    assert opened.headers["content-security-policy"] == "default-src 'none'; sandbox"
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert (deleted.status_code, gone.status_code) == (200, 404)


async def _admins_business(admin: Web) -> str:
    """A business the admin makes (only the admin may, for now), waiting for approval."""
    await _approve_everyone(admin)  # the admin's own account starts as pending too
    made = await admin.browser.post(
        "/api/businesses", json={"name": "Warung"}, headers=admin.change_headers()
    )
    assert made.status_code == 200
    return str(made.json()["business_id"])


async def test_a_business_waits_then_shares_an_invite_link(admin: Web) -> None:
    business_id = await _admins_business(admin)
    path = f"/api/businesses/{business_id}/invites"
    too_early = await admin.browser.post(path, headers=admin.change_headers())
    await _approve_everyone(admin)
    link = (await admin.browser.post(path, headers=admin.change_headers())).json()["link"]
    assert BUSINESS_NOTICE in admin.notices
    assert too_early.status_code == 403
    assert link.startswith("https://t.me/ava_test_bot?start=join_")


async def test_only_the_admin_can_create_a_business_for_now(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    refused = await web.browser.post(
        "/api/businesses", json={"name": "Warung"}, headers=web.change_headers()
    )
    assert refused.status_code == 403
    assert refused.json()["detail"] == "only the admin can create a business for now"
    assert BUSINESS_NOTICE not in web.notices + admin.notices
    assert (await web.browser.get("/api/businesses")).json()["businesses"] == []


async def test_nobody_reads_a_business_they_are_not_in(web: Web, admin: Web) -> None:
    business_id = await _admins_business(admin)
    await _approve_everyone(admin)
    await _signed_in_and_approved(web, admin, OTHER_ID)
    response = await web.browser.get("/api/entries", params={"business_id": business_id})
    assert (response.status_code, response.json()["reason"]) == (403, "not_a_member")


async def test_deleting_from_the_web_can_be_undone(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    deleted = await web.browser.post("/api/deletion", headers=web.change_headers())
    refused = await web.browser.get("/api/entries")
    undone = await web.browser.delete("/api/deletion", headers=web.change_headers())
    assert deleted.json()["status"] == "pending"
    assert refused.status_code == 404  # Ava uses nothing of theirs during the grace period
    assert undone.json()["status"] == "cancelled"


async def test_me_says_when_a_pending_deletion_takes_effect(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    before = (await web.browser.get("/api/me")).json()
    deleted = (await web.browser.post("/api/deletion", headers=web.change_headers())).json()
    during = (await web.browser.get("/api/me")).json()
    await web.browser.delete("/api/deletion", headers=web.change_headers())
    after = (await web.browser.get("/api/me")).json()
    assert before["delete_after"] is None
    assert (during["signed_in"], during["delete_after"]) == (True, deleted["delete_after"])
    assert after["delete_after"] is None


async def test_a_category_chosen_on_the_web_is_saved(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    draft = await web.browser.post(
        "/api/entries/drafts", json={"text": "nonton bareng 50rb"}, headers=web.change_headers()
    )
    saved = await web.browser.post(
        f"/api/entries/drafts/{draft.json()['draft_id']}/confirm",
        json={"category": "Makan"},
        headers=web.change_headers(),
    )
    assert draft.json()["category"] == "Hiburan"
    assert saved.json()["category"] == "Makan"


async def test_only_the_admin_opens_the_activity_dashboard(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await _save_by_form(web)
    refused = await web.browser.get("/api/admin/activity")
    shown = await admin.browser.get("/api/admin/activity", params={"hours": 1})
    assert refused.status_code == 403
    assert {r["kind"] for r in shown.json()["requests"]} >= {"draft", "confirm"}
    assert "traces_url" in shown.json()


async def test_a_person_downloads_their_data_as_one_zip(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await _save_by_form(web, name="Sewa")
    response = await web.browser.get("/api/export")
    assert response.headers["content-type"] == "application/zip"
    assert response.content[:2] == b"PK"  # a ZIP file


async def _thread(web: Web, **params: str) -> list[dict[str, Any]]:
    response = await web.browser.get("/api/chat", params=params)
    assert response.status_code == 200
    return response.json()["messages"]


async def test_a_message_sent_on_telegram_shows_in_the_web_thread(web: Web, admin: Web) -> None:
    context = BotContext(AvaClient(web.ava, CALLER_KEY), admin_telegram_id=ADMIN_TELEGRAM_ID)
    session = FakeSession()
    on_telegram = Person(
        build_dispatcher(context), Bot(FAKE_TOKEN, session=session), PERSON_ID, "T"
    )
    await on_telegram.say("/start")
    await on_telegram.tap(last_buttons(session)[0])  # accepts the agreement (D35)
    await _approve_everyone(admin)
    await on_telegram.say("bakso 20rb")
    await web.sign_in(PERSON_ID)
    messages = await _thread(web)
    assert [(m["kind"], m["channel"], m["text"]) for m in messages] == [
        ("entry", "telegram", "bakso 20rb")
    ]


async def test_a_question_asked_on_the_web_joins_the_thread(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await web.browser.post(
        "/api/questions", json={"question": "berapa sewa?"}, headers=web.change_headers()
    )
    first = (await _thread(web))[0]
    await web.browser.post("/api/chat/topics", json={}, headers=web.change_headers())
    newer = await _thread(web, after=first["message_id"])
    assert (first["kind"], first["channel"]) == ("question", "web")
    assert [(m["kind"], m["channel"]) for m in newer] == [("topic", "web")]


async def test_starting_a_topic_needs_the_sessions_csrf_token(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    response = await web.browser.post("/api/chat/topics", json={})
    assert response.status_code == 403


async def test_a_message_typed_in_ask_joins_the_thread_as_an_entry(web: Web, admin: Web) -> None:
    await _signed_in_and_approved(web, admin)
    await web.browser.post(
        "/api/entries/drafts", json={"text": "kopi 35rb"}, headers=web.change_headers()
    )
    assert [(m["kind"], m["channel"]) for m in await _thread(web)] == [("entry", "web")]
