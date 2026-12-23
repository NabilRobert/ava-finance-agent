"""The web back end serves the Vue app: its files, and index.html for any page address,
so reloading /entries or opening a shared /ask link draws the app, not a 404."""

from pathlib import Path

import httpx
from aiogram.types import InlineKeyboardMarkup

from web.app import create_web_app

from ..support.web_harness import web_settings

INDEX = "<!doctype html><title>Ava</title>"


async def _record(_text: str, _buttons: InlineKeyboardMarkup | None) -> None:
    return None


def _browser(static_dir: Path) -> httpx.AsyncClient:
    static_dir.mkdir()
    (static_dir / "index.html").write_text(INDEX)
    (static_dir / "app.js").write_text("console.log('ava')")
    (static_dir / "assets").mkdir()
    (static_dir / "assets" / "index-abc123.js").write_text("console.log('built')")
    settings = web_settings().model_copy(update={"static_dir": static_dir})
    ava = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200)))
    app = create_web_app(settings, ava, _record)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://web")


async def test_a_page_address_gets_the_app(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/entries")
    assert (response.status_code, response.text) == (200, INDEX)


async def test_a_real_file_is_served_as_itself(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/app.js")
    assert response.text == "console.log('ava')"


async def test_an_unknown_api_address_is_still_not_found(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/api/nothing-here")
    assert response.status_code == 404


async def test_the_page_is_checked_again_on_every_visit(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/entries")
    assert response.headers["cache-control"] == "no-cache"


async def test_a_built_file_named_by_its_content_is_kept(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/assets/index-abc123.js")
    assert "immutable" in response.headers["cache-control"]


async def test_an_old_builds_missing_file_is_not_found(tmp_path: Path) -> None:
    async with _browser(tmp_path / "dist") as browser:
        response = await browser.get("/assets/index-gone999.js")
    assert response.status_code == 404
