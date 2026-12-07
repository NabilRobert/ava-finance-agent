"""Where the pipeline reads from and writes to, from the environment or .env."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingSettingError(RuntimeError):
    pass


class Settings(BaseSettings):
    # populate_by_name: code and tests can set the Telegram fields by their Python names.
    model_config = SettingsConfigDict(
        env_prefix="AVA_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Ava's own login: only the generator uses it, standing in for Ava.
    app_database_url: str | None = None
    # The read-only login that can SELECT the metadata tables and nothing else (N4).
    pipeline_database_url: str | None = None
    warehouse_path: Path = Path("data/warehouse.duckdb")
    lake_dir: Path = Path("data/lake")
    # Alerts go to one Telegram account only, the admin's (D23); both live in .env, never here.
    telegram_bot_token: str | None = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    admin_telegram_id: int | None = Field(default=None, validation_alias="AVA_ADMIN_TELEGRAM_ID")
    # agent-observability's viewer, read by the watcher (orchestration/watch.py); unset, it
    # doesn't run. The services must send traces (OTEL_EXPORTER_OTLP_ENDPOINT) for it to see.
    traces_query_url: str | None = None
    watched_services: list[str] = Field(default_factory=lambda: ["ava", "ava-bot", "ava-web"])
    # The key behind owners' pseudonyms in the marts (transform/macros/owner_key.sql). dbt
    # reads it from its environment, so run_dbt passes it on from .env too.
    owner_pseudonym_key: str | None = None
    # The marts, copied for the Evidence dashboard (dashboard/, D12).
    dashboard_path: Path = Path("data/dashboard.duckdb")
    # Written by `generate`; the BigQuery load accepts only these owners (D29).
    synthetic_owners_path: Path = Path("data/synthetic_owners.json")

    def require_app_url(self) -> str:
        return _require(self.app_database_url, "AVA_APP_DATABASE_URL")

    def require_pipeline_url(self) -> str:
        return _require(self.pipeline_database_url, "AVA_PIPELINE_DATABASE_URL")


def _require(value: str | None, name: str) -> str:
    if not value:
        raise MissingSettingError(f"{name} is not set: copy .env.example to .env and fill it in")
    return value
