"""Which Google Cloud project and datasets the BigQuery target uses, from .env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class BigQuerySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AVA_BIGQUERY_", env_file=".env", extra="ignore")

    project: str | None = None
    # Must match the datasets' location in ops/terraform (variables.tf).
    location: str = "US"
    raw_dataset: str = "ava_raw"
    dataset: str = "ava_marts"

    def require_project(self) -> str:
        if not self.project:
            raise RuntimeError(
                "AVA_BIGQUERY_PROJECT is not set: add your Google Cloud project id to .env"
            )
        return self.project

    def dbt_environment(self) -> dict[str, str]:
        """dbt reads its profile from the process environment, not from .env."""
        return {
            "AVA_BIGQUERY_PROJECT": self.require_project(),
            "AVA_BIGQUERY_LOCATION": self.location,
            "AVA_BIGQUERY_RAW_DATASET": self.raw_dataset,
            "AVA_BIGQUERY_DATASET": self.dataset,
        }
