"""Runs the dbt project in transform/ against the warehouse the ingest fills.

`dbt build` runs models and their checks in dependency order: a failed block
check skips everything downstream of it, so the marts keep their last good
state (phase 4, section 5). The checks themselves live in the dbt project.

dbt runs as a subprocess, as Dagster's dbt integration does: dbt-duckdb keeps
its own connection open inside a process, and DuckDB refuses a second
connection to the same file with different settings.
"""

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from pipeline.settings import Settings

TRANSFORM_DIR = Path(__file__).resolve().parents[2] / "transform"
WAREHOUSE_PATH_ENV = "AVA_WAREHOUSE_PATH"
PSEUDONYM_KEY_ENV = "AVA_OWNER_PSEUDONYM_KEY"
# The dbt installed next to this interpreter, so the venv's and the image's dbt are used.
DBT_EXECUTABLE = Path(sys.executable).parent / "dbt"


def run_dbt(warehouse_path: Path, *arguments: str, extra: Mapping[str, str] | None = None) -> bool:
    """Runs one dbt command on the given warehouse; True if every node passed.

    `extra` adds environment variables, such as the BigQuery target's project. The
    pseudonym key goes on from .env as well, since dbt sees only the process environment.
    """
    environment = {**os.environ, **(extra or {}), WAREHOUSE_PATH_ENV: str(warehouse_path.resolve())}
    key = Settings().owner_pseudonym_key
    if key:
        environment.setdefault(PSEUDONYM_KEY_ENV, key)
    project = ["--project-dir", str(TRANSFORM_DIR), "--profiles-dir", str(TRANSFORM_DIR)]
    completed = subprocess.run(
        [str(DBT_EXECUTABLE), *arguments, *project], env=environment, check=False
    )
    return completed.returncode == 0


def build_marts(warehouse_path: Path) -> bool:
    """Staging, checks, intermediate and marts, in order."""
    return run_dbt(warehouse_path, "build")


def check_freshness(warehouse_path: Path) -> bool:
    """False if Ava's newest row is more than 2 hours old (Ava may have stopped writing)."""
    return run_dbt(warehouse_path, "source", "freshness")
