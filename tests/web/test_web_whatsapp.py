"""The web's WhatsApp routes (D71, W3), through Yosan: a signed-in person gets a code and its
wa.me link, sees "connected" once the chat's YA lands, and disconnects. What Yosan does with
each call is tested against Yosan (tests/whatsapp/test_whatsapp_connect.py); here only the
pass-through.
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT, headers
from ..support.web_harness import ADMIN_TELEGRAM_ID, Web, ava_http, sign_in_approved, web_for

PERSON_ID = 4646
NUMBER = "628000000001"
LID = "111222333@lid"


@pytest.fixture
async def web(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[Web]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as signed_in:
        async with web_for(ava) as admin:
            await admin.sign_in(ADMIN_TELEGRAM_ID)
            await sign_in_approved(signed_in, admin, PERSON_ID)
        yield signed_in


async def _sent_from_whatsapp(web: Web, code: str) -> None:
    """What the WhatsApp service does with "HUBUNGKAN <code>" and the "YA" after it."""
    body = {"code": code, "whatsapp_id": LID}
    await web.ava.post("/v1/whatsapp/claims", json=body, headers=headers())
    await web.ava.post("/v1/whatsapp/confirmations", json={"whatsapp_id": LID}, headers=headers())


async def test_the_card_shows_whatsapp_on_and_not_yet_connected(web: Web) -> None:
    found = (await web.browser.get("/api/whatsapp")).json()
    assert found == {
        "is_on": True,
        "chat_link": f"https://wa.me/{NUMBER}",
        "connected_at": None,
        "is_only_way_in": False,
        "is_only_chat": False,
        "is_move_waiting": False,
        "operator_contact": OPERATOR_CONTACT,
    }


async def test_a_code_from_the_web_comes_with_its_link(web: Web) -> None:
    made = (await web.browser.post("/api/whatsapp/code", headers=web.change_headers())).json()
    assert made["link"] == f"https://wa.me/{NUMBER}?text=HUBUNGKAN%20{made['code']}"


async def test_the_card_sees_the_connection_once_ya_lands(web: Web) -> None:
    made = (await web.browser.post("/api/whatsapp/code", headers=web.change_headers())).json()
    await _sent_from_whatsapp(web, str(made["code"]))
    found = (await web.browser.get("/api/whatsapp")).json()
    assert found["connected_at"] is not None


async def test_disconnecting_from_the_web_ends_the_connection(web: Web) -> None:
    made = (await web.browser.post("/api/whatsapp/code", headers=web.change_headers())).json()
    await _sent_from_whatsapp(web, str(made["code"]))
    dropped = await web.browser.delete("/api/whatsapp", headers=web.change_headers())
    found = (await web.browser.get("/api/whatsapp")).json()
    assert dropped.status_code == 200
    assert found["connected_at"] is None


async def test_a_code_needs_the_change_header(web: Web) -> None:
    response = await web.browser.post("/api/whatsapp/code")
    assert response.status_code == 403
