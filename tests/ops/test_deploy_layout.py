"""The server's Dagster layout (ops/deploy/compose.prod.yaml, D7): a long-lived code server
and a daemon that connects to it. A daemon that loads the module itself throws its code
process away and starts a fresh one every minute (Dagster's RELOAD_WORKSPACE_INTERVAL),
which kept a CPU busy and two ~400 MB processes alive at once on the server."""

from pathlib import Path
from typing import TypedDict

import yaml

from ..support.compose_yaml import ComposeFile, ComposeService, compose_file

DEPLOY = Path(__file__).resolve().parents[2] / "ops"
DEFINITIONS_MODULE = "pipeline.orchestration.definitions"


class GrpcServer(TypedDict):
    """Where the daemon finds the code server (ops/dagster/workspace.yaml)."""

    host: str
    port: int
    location_name: str


class WorkspaceEntry(TypedDict):
    grpc_server: GrpcServer


class Workspace(TypedDict):
    load_from: list[WorkspaceEntry]


def _compose() -> ComposeFile:
    return compose_file(DEPLOY / "deploy" / "compose.prod.yaml")


def _compose_services() -> dict[str, ComposeService]:
    return _compose()["services"]


def _command(service: ComposeService) -> str:
    return " ".join(service["command"])


def _workspace_server() -> GrpcServer:
    workspace: Workspace = yaml.safe_load((DEPLOY / "dagster" / "workspace.yaml").read_text())
    return workspace["load_from"][0]["grpc_server"]


def test_the_daemon_reaches_the_code_server_instead_of_loading_the_module_itself() -> None:
    daemon_command = _command(_compose_services()["pipeline"])
    assert "dagster-daemon run -w /app/ops/workspace.yaml" in daemon_command
    assert f"-m {DEFINITIONS_MODULE}" not in daemon_command


def test_the_workspace_points_at_the_code_server_and_keeps_the_location_name() -> None:
    services = _compose_services()
    server = _workspace_server()
    assert server["host"] == "pipeline-code"
    assert f"-m {DEFINITIONS_MODULE}" in _command(services["pipeline-code"])
    assert f"-p {server['port']}" in _command(services["pipeline-code"])
    # The name the daemon gave the module before: the schedules keep their state and history.
    assert server["location_name"] == DEFINITIONS_MODULE


def test_the_daemon_starts_only_once_the_code_server_answers() -> None:
    services = _compose_services()
    assert services["pipeline"]["depends_on"]["pipeline-code"]["condition"] == "service_healthy"
    assert "grpc-health-check" in " ".join(services["pipeline-code"]["healthcheck"]["test"])


def test_the_server_runs_the_images_ci_publishes_and_backups_check_the_same_one() -> None:
    """CI publishes ghcr.io/nabilrobert/ava-{app,pipeline}:main (ci.yml: images); the server
    pulls them, and the backup scripts refuse to run without that same app image."""
    services = _compose_services()
    app_image = "ghcr.io/nabilrobert/ava-app:main"
    for name in ("ava", "bot", "web", "jobs", "migrate"):
        assert services[name]["image"] == app_image, name
    for name in ("pipeline", "pipeline-code"):
        assert services[name]["image"] == "ghcr.io/nabilrobert/ava-pipeline:main", name
    settings = (DEPLOY / "backup" / "settings.sh").read_text()
    assert f"APP_IMAGE={app_image}" in settings


def test_only_yosans_api_is_given_the_google_sheets_key() -> None:
    """D62: the bot and the web never see the key file."""
    holders = [name for name, service in _compose_services().items() if service.get("secrets")]
    assert holders == ["ava"]
    assert _compose_services()["ava"]["secrets"] == ["google-sheets-key"]


def test_the_server_starts_without_a_google_sheets_key() -> None:
    """With no key file named in .env, /dev/null stands in, so `up` works and the sheet
    stays off until GOOGLE_SHEETS_KEY_FILE is set."""
    key = _compose()["secrets"]["google-sheets-key"]
    assert key["file"] == "${GOOGLE_SHEETS_KEY_HOST_FILE:-/dev/null}"


def test_every_service_caps_its_log_files() -> None:
    """The server has no daemon.json, so Docker's json-file logs would grow until the disk
    fills (found at the 16db113 deploy); each service rotates its own instead."""
    for name, service in _compose_services().items():
        logging = service.get("logging", {})
        assert logging.get("driver") == "json-file", name
        assert logging["options"]["max-size"] and logging["options"]["max-file"], name


BANK_NAMES = {"BANK_NUMBER", "BANK_NAME", "BANK_PROVIDER"}


def _env_files(service: ComposeService) -> list[str]:
    files = service.get("env_file", [])
    return [files] if isinstance(files, str) else files


def test_only_yosans_api_gets_the_bank_details() -> None:
    """They sit in .env (D133), which every app service reads; a blank set here wins over it
    and counts as not set. A new service that reads .env fails this until it has the blanks."""
    reading_env = {
        name: service
        for name, service in _compose_services().items()
        if ".env" in _env_files(service)
    }
    assert {"ava", "bot", "web", "whatsapp", "jobs", "pipeline"} <= set(reading_env)
    blanked = {
        name
        for name, service in reading_env.items()
        if {key for key, value in service["environment"].items() if value == ""} >= BANK_NAMES
    }
    assert set(reading_env) - blanked == {"ava"}
    assert not BANK_NAMES & set(reading_env["ava"]["environment"])


def test_the_example_settings_hold_no_bank_details() -> None:
    for example in (DEPLOY / "deploy" / "env.example", DEPLOY.parent / ".env.example"):
        lines = example.read_text().splitlines()
        assert {f"{name}=CHANGE_ME" for name in BANK_NAMES} <= set(lines), example.name
