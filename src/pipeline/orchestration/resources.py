"""What every step shares: the pipeline's settings, its alerts, and how failures retry.

Settings are read from the environment or .env when a step runs, never passed as
Dagster config, so no database URL or bot token appears in a run's config or in
Dagster's UI. Retries are for failures that heal themselves (phase 4, section 5): a
lost connection or a busy file retries 3 times with growing waits; anything else, such
as bad data, fails at once, because bad data is still bad five minutes later.
"""

import os
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

import dagster as dg
import duckdb
from sqlalchemy.exc import InterfaceError, OperationalError

from pipeline.alerts import Alerts, alerts_from
from pipeline.ingest.warehouse import open_warehouse
from pipeline.settings import Settings
from pipeline.transform import WAREHOUSE_PATH_ENV

RETRIES = 3
FIRST_RETRY_DELAY_SECONDS = 30  # then 60 and 120: Backoff.EXPONENTIAL doubles it
RETRY_POLICY = dg.RetryPolicy(
    max_retries=RETRIES, delay=FIRST_RETRY_DELAY_SECONDS, backoff=dg.Backoff.EXPONENTIAL
)
# Connection refused or reset (OSError), timeouts, the database going away, and DuckDB
# finding its file locked by another process.
SELF_HEALING_ERRORS: tuple[type[BaseException], ...] = (
    OSError,
    TimeoutError,
    OperationalError,
    InterfaceError,
    duckdb.IOException,
)


# Generic only in Dagster's type hints: at run time it takes no type argument.
class PipelineResource(dg.ConfigurableResource):  # pyright: ignore[reportMissingTypeArgument]
    """The pipeline's settings and alerts. Tests subclass it to point at their own."""

    def settings(self) -> Settings:
        return Settings()

    def alerts(self) -> Alerts:
        return alerts_from(self.settings())

    @contextmanager
    def warehouse(self) -> Generator[duckdb.DuckDBPyConnection]:
        connection = open_warehouse(self.settings().warehouse_path)
        try:
            yield connection
        finally:
            connection.close()


def retrying_only_self_healing[T](work: Callable[[], T]) -> T:
    """Runs `work`; a failure that won't heal by itself is marked as not to be retried."""
    try:
        return work()
    except SELF_HEALING_ERRORS:
        raise
    except Exception as error:
        raise dg.Failure(
            description=f"{type(error).__name__}: not retried, it won't heal by waiting",
            allow_retries=False,
        ) from error


@contextmanager
def warehouse_path_for_dbt(warehouse_path: Path) -> Generator[None]:
    """dbt reads the warehouse's path from the environment (transform/profiles.yml), and
    dagster-dbt passes the step's environment on; set only while dbt runs."""
    before = os.environ.get(WAREHOUSE_PATH_ENV)
    os.environ[WAREHOUSE_PATH_ENV] = str(warehouse_path.resolve())
    try:
        yield
    finally:
        if before is None:
            del os.environ[WAREHOUSE_PATH_ENV]
        else:
            os.environ[WAREHOUSE_PATH_ENV] = before
