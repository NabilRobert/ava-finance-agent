"""Yosan's sign-in stack for the Playwright journeys (web/e2e). TEST ONLY.

One process, all on 127.0.0.1, for one Playwright worker:
- a fresh database `e2e_<random>` on the test Postgres, migrated to head and dropped on exit;
- Ava in-process with FakeEmailSender and the scripted model, built by the same harness the
  pytest web tests use (tests/support/web_harness.py: ava_http). No production entry point
  (`ava serve`, the compose files) can reach the fake sender: it is passed in only here;
- the web back end serving the built page (web/dist), with EMAIL_SIGNIN_ON, WEB_SIGNUP_ON
  and REPORTS_ON on and the Turnstile check faked, so CI calls no Cloudflare;
- the outbox (outbox.py) on a port of its own: the codes the fake sender kept, and the bot's
  side of Telegram. The app itself gains no route.

When both servers answer it prints one line, `E2E READY {"web": ..., "outbox": ...}`, which
the worker fixture (support/fixtures.ts) waits for. Run from the repo root:

    PYTHONPATH=. uv run --frozen python web/e2e/stack.py
"""

import asyncio
import json
import signal
import socket
import sys
import tempfile
import uuid
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

import uvicorn
from aiogram.types import InlineKeyboardMarkup
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from outbox import Bot, outbox_app
from sqlalchemy.ext.asyncio import create_async_engine

from ava.signin.email_sender import FakeEmailSender
from tests.conftest import REPO_ROOT, Databases, database_url, run_as_admin
from tests.support.web_harness import ava_http, passing_turnstile, web_settings
from web.app import create_web_app
from web.messengers import Messengers

HOST = "127.0.0.1"  # this machine only
STATIC_DIR = REPO_ROOT / "web" / "dist"  # `vite build` writes it; `npm run e2e` builds first
# Cloudflare's published always-pass site key, so the page draws its (stubbed) widget.
TURNSTILE_TEST_SITE_KEY = "1x00000000000000000000AA"
READY = "E2E READY"
ROLES_LOCK_KEY = 7_340_001  # any number of our own; only the stacks take this lock


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


async def create_database() -> str:
    """A database of its own, as the pytest template is made (tests/conftest.py)."""
    name = f"e2e_{uuid.uuid4().hex[:8]}"
    roles_sql = (REPO_ROOT / "ops" / "db" / "roles.sql").read_text(encoding="utf-8")
    # Roles are the whole server's, not one database's: two workers starting at once on CI's
    # fresh server both saw no ava_owner and both created it, and one failed on pg_authid's
    # unique name. The lock lines them up; it is the connection's, so it goes when it closes.
    await run_as_admin(
        f"SELECT pg_advisory_lock({ROLES_LOCK_KEY})",
        roles_sql,
        f"SELECT pg_advisory_unlock({ROLES_LOCK_KEY})",
        f'CREATE DATABASE "{name}" OWNER ava_owner',
    )
    extensions_sql = (REPO_ROOT / "ops" / "db" / "extensions.sql").read_text(encoding="utf-8")
    await run_as_admin(extensions_sql, database=name)
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url("ava_owner", name)
    # Alembic runs its own event loop inside upgrade, so it runs off this one.
    await asyncio.to_thread(command.upgrade, config, "head")
    return name


@asynccontextmanager
async def databases_for(name: str) -> AsyncGenerator[Databases]:
    engines = Databases(
        app=create_async_engine(database_url("ava_app", name)),
        pipeline=create_async_engine(database_url("ava_pipeline", name)),
        owner=create_async_engine(database_url("ava_owner", name)),
    )
    try:
        yield engines
    finally:
        for engine in (engines.app, engines.pipeline, engines.owner):
            await engine.dispose()
        await run_as_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def web_app_on(ava: Bot) -> FastAPI:
    """The web back end as on the server, but its bot messages are printed, not sent."""
    settings = web_settings(
        is_email_signin_on=True, is_web_signup_on=True, is_reports_on=True
    ).model_copy(
        update={
            "static_dir": STATIC_DIR,
            "cookie_secure": False,  # plain http on 127.0.0.1
            "turnstile_site_key": TURNSTILE_TEST_SITE_KEY,
        }
    )

    async def notify_admin(text: str, _buttons: InlineKeyboardMarkup) -> None:
        print(f"[bot -> admin] {text}", flush=True)

    async def start_setup(telegram_id: int, language: str | None) -> None:
        print(f"[bot -> {telegram_id}] first setup ({language})", flush=True)

    async def tell(telegram_id: int, text: str) -> None:
        print(f"[bot -> {telegram_id}] {text}", flush=True)

    async def tell_with_buttons(
        telegram_id: int, text: str, _buttons: InlineKeyboardMarkup
    ) -> None:
        print(f"[bot -> {telegram_id}] {text} (buttons)", flush=True)

    messengers = Messengers(start_setup, tell, tell_with_buttons)
    return create_web_app(settings, ava.http, notify_admin, messengers, passing_turnstile)


class SharedSignalsServer(uvicorn.Server):
    """A uvicorn server that leaves SIGTERM to serve(): uvicorn's own handler re-raises the
    signal once it has stopped, which kills the process before the database is dropped."""

    @contextmanager
    def capture_signals(self) -> Generator[None]:
        yield


async def serve(apps: dict[str, FastAPI]) -> None:
    """Every app on its own port until SIGTERM or SIGINT (the fixture stops the worker's
    stack so), or until one stops on its own; then all stop."""
    servers = {
        name: SharedSignalsServer(
            uvicorn.Config(app, host=HOST, port=free_port(), log_level="warning")
        )
        for name, app in apps.items()
    }

    def stop_all() -> None:
        for server in servers.values():
            server.should_exit = True

    loop = asyncio.get_running_loop()
    for stop_signal in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(stop_signal, stop_all)
    tasks = [asyncio.create_task(server.serve()) for server in servers.values()]
    while not all(server.started for server in servers.values()):
        if any(task.done() for task in tasks):
            break  # one failed to start: fall through, so its error shows
        await asyncio.sleep(0.05)
    urls = {name: f"http://{HOST}:{server.config.port}" for name, server in servers.items()}
    print(f"{READY} {json.dumps(urls)}", flush=True)
    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    stop_all()
    await asyncio.gather(*tasks, return_exceptions=True)


# Made up (an Indonesian mobile prefix and zeros), so Account shows its WhatsApp row.
WHATSAPP_NUMBER = "6280000000000"


async def main() -> None:
    if not STATIC_DIR.joinpath("index.html").exists():
        sys.exit("web/dist is missing: run `npm run build` in web/ first (npm run e2e does)")
    name = await create_database()
    sender = FakeEmailSender()
    with tempfile.TemporaryDirectory(prefix="yosan-e2e-files-") as files_dir:
        async with (
            databases_for(name) as databases,
            ava_http(
                databases,
                Path(files_dir),
                email_sender=sender,
                is_web_signup_on=True,
                is_reports_on=True,
                whatsapp_number=WHATSAPP_NUMBER,
            ) as http,
        ):
            bot = Bot(http, databases.owner, sender)
            await serve({"web": web_app_on(bot), "outbox": outbox_app(bot)})


if __name__ == "__main__":
    asyncio.run(main())
