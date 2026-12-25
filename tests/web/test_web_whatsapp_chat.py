"""The web's public read of Yosan's WhatsApp chat link (GET /api/whatsapp/chat), for the
signed-out sign-in page's and About's "Chat on WhatsApp": no session, nothing about anyone,
only whether WhatsApp is on and wa.me/<number>."""

from pathlib import Path

import pytest

from ..conftest import Databases
from ..support.web_harness import ava_http, web_for

NUMBER = "628000000001"


async def _chat(databases: Databases, tmp_path: Path) -> tuple[int, dict[str, object], str]:
    """The status, body and Cache-Control a signed-out browser gets."""
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as signed_out:
        response = await signed_out.browser.get("/api/whatsapp/chat")
    return response.status_code, response.json(), response.headers.get("cache-control", "")


async def test_a_signed_out_browser_reads_only_whether_whatsapp_is_on_and_its_chat_link(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    status, body, _ = await _chat(databases, tmp_path)
    assert (status, body) == (200, {"is_on": True, "chat_link": f"https://wa.me/{NUMBER}"})


async def test_the_public_chat_link_is_absent_while_yosan_has_no_whatsapp_number(
    databases: Databases, tmp_path: Path
) -> None:
    _, body, _ = await _chat(databases, tmp_path)
    assert body == {"is_on": False, "chat_link": None}


async def test_browsers_may_keep_the_public_chat_link_for_a_few_minutes(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    _, _, cache = await _chat(databases, tmp_path)
    assert cache == "public, max-age=300"
