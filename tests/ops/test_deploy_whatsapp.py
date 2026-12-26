"""WhatsApp on the server (ops/deploy/compose.prod.yaml, D72): WAHA pinned and private, the
service reachable only by WAHA, and both off until the number is linked.

Adapted from the finance tracker's deploy tests (financed-the-tracker, tests/test_deploy.py
at f9482b5), for Yosan's compose file. One difference: Yosan reads receipt photos, so WAHA
fetches one through its API when asked, while events still carry none."""

import json
import re
from pathlib import Path

import pytest

from ..support.compose_yaml import ComposeService, compose_file

REPO = Path(__file__).resolve().parents[2]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
COMPOSE_FILES = ("ops/deploy/compose.prod.yaml", "ops/waha/compose.dev.yaml")


def _services(path: str = COMPOSE_FILES[0]) -> dict[str, ComposeService]:
    return compose_file(REPO / path)["services"]


@pytest.mark.parametrize("path", COMPOSE_FILES)
def test_waha_is_pinned_by_digest_with_its_panels_off(path: str) -> None:
    waha = _services(path)["waha"]
    assert DIGEST.search(waha["image"])
    assert waha["environment"]["WAHA_DASHBOARD_ENABLED"] == "False"
    assert waha["environment"]["WHATSAPP_SWAGGER_ENABLED"] == "False"
    assert waha["environment"]["WHATSAPP_DEFAULT_ENGINE"] == "GOWS"
    assert waha["mem_limit"] == "768m"


@pytest.mark.parametrize("path", COMPOSE_FILES)
def test_waha_holds_only_the_hash_of_its_key(path: str) -> None:
    environment = _services(path)["waha"]["environment"]
    assert environment["WAHA_API_KEY"].startswith("${WAHA_API_KEY_SHA512")
    assert "WAHA_NO_API_KEY" not in environment


@pytest.mark.parametrize("path", COMPOSE_FILES)
def test_waha_never_makes_up_a_panel_password_to_print(path: str) -> None:
    """Unset, WAHA invents panel passwords and writes them to its log."""
    environment = _services(path)["waha"]["environment"]
    for name in ("WAHA_DASHBOARD_PASSWORD", "WHATSAPP_SWAGGER_PASSWORD"):
        assert environment[name].startswith("${WAHA_UNUSED_PANEL_PASSWORD")


@pytest.mark.parametrize("path", COMPOSE_FILES)
def test_events_carry_no_photos_and_the_api_fetches_one_on_request(path: str) -> None:
    environment = _services(path)["waha"]["environment"]
    assert environment["WHATSAPP_DOWNLOAD_MEDIA"] == "false"
    assert environment["WAHA_EVENTS_DOWNLOAD_MEDIA"] == "false"
    assert environment["WAHA_API_DOWNLOAD_MEDIA"] == "true"


@pytest.mark.parametrize("path", COMPOSE_FILES)
def test_waha_publishes_on_loopback_only(path: str) -> None:
    [port] = _services(path)["waha"]["ports"]
    assert port.startswith("127.0.0.1:") or port.startswith("${AVA_WAHA_PUBLISH:-127.0.0.1:")


def test_waha_runs_locked_down_and_not_as_root_on_the_server() -> None:
    waha = _services()["waha"]
    assert waha["user"] == "10001:10001"
    assert waha["read_only"] is True
    assert waha["cap_drop"] == ["ALL"]
    assert waha["security_opt"] == ["no-new-privileges:true"]


def test_the_whatsapp_service_publishes_no_port_and_reaches_waha_by_name() -> None:
    whatsapp = _services()["whatsapp"]
    assert "ports" not in whatsapp
    assert whatsapp["environment"]["WAHA_URL"] == "http://waha:3000"
    assert whatsapp["command"][:2] == ["ava-whatsapp", "run"]


def test_waha_calls_the_service_over_the_compose_network() -> None:
    session = json.loads((REPO / "ops/waha/session.example.json").read_text())
    [webhook] = session["config"]["webhooks"]
    port = _services()["whatsapp"]["command"][-1]
    assert webhook["url"] == f"http://whatsapp:{port}/webhook"
    assert set(webhook["events"]) == {"message", "session.status"}
    assert "hmac" in webhook


def test_waha_stores_direct_chats_only() -> None:
    """GOWS saves the messages of every chat it hears in waha-sessions/ unless the chat's
    type is ignored, so a group the number is added to would be stored whole. Our own
    webhook drops groups, status and channels too (waha.py), as a second line."""
    session = json.loads((REPO / "ops/waha/session.example.json").read_text())
    assert session["config"]["ignore"] == {"status": True, "groups": True, "channels": True}


def test_whatsapp_stays_off_until_its_profile_is_switched_on() -> None:
    services = _services()
    assert services["waha"]["profiles"] == ["whatsapp"]
    assert services["whatsapp"]["profiles"] == ["whatsapp"]


def test_the_linked_accounts_stay_out_of_git() -> None:
    ignored = (REPO / ".gitignore").read_text().splitlines()
    assert "ops/deploy/waha-sessions/" in ignored
    assert "ops/waha/dev-sessions/" in ignored
    assert "./waha-sessions:/app/.sessions" in _services()["waha"]["volumes"]
