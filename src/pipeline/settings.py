"""Where the pipeline reads from and writes to, from the environment or .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingSettingError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    # Ava's own login: only the generator uses it, standing in for Ava.
    app_database_url: str | None = None
    # The read-only login that can SELECT the metadata tables and nothing else (N4).
    pipeline_database_url: str | None = None
    warehouse_path: Path = Path("data/warehouse.duckdb")
    lake_dir: Path = Path("data/lake")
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
