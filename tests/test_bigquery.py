"""The BigQuery target (D29): only synthetic data leaves, loads replace, and the compare is strict.

No test talks to Google: the loader gets a fake client, and the comparison
gets two DuckDB queries standing in for the two warehouses.
"""

import random
import uuid
from pathlib import Path
from typing import cast

import duckdb
import pyarrow.parquet as pq
import pytest
from google.cloud import bigquery

from pipeline.bigquery.compare import FINGERPRINTS, Measure, Query, compare_warehouses
from pipeline.bigquery.load import export_raw_tables, load_raw_tables
from pipeline.bigquery.settings import BigQuerySettings
from pipeline.ingest.run import IngestTarget, ingest
from pipeline.ingest.warehouse import open_warehouse
from pipeline.synthetic_owners import (
    NotSyntheticError,
    read_owner_ids,
    record_owner_ids,
    require_only_synthetic,
)
from tests.conftest import Databases
from tests.support.worlds import small_world
from world.generate import generate_world
from world.population import build_population

USER = str(uuid.uuid4())
BUSINESS = str(uuid.uuid4())
STRANGER = str(uuid.uuid4())


@pytest.fixture
def warehouse(tmp_path: Path) -> duckdb.DuckDBPyConnection:
    connection = open_warehouse(tmp_path / "warehouse.duckdb")
    request_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO raw_requests (request_id, user_id, business_id) VALUES (?, ?, ?)",
        [request_id, USER, BUSINESS],
    )
    connection.execute(
        "INSERT INTO raw_steps (step_id, request_id) VALUES (?, ?)", [str(uuid.uuid4()), request_id]
    )
    connection.execute("INSERT INTO raw_feedback (request_id) VALUES (?)", [request_id])
    return connection


@pytest.fixture
def owners_path(tmp_path: Path) -> Path:
    path = tmp_path / "synthetic_owners.json"
    record_owner_ids(path, [uuid.UUID(USER), uuid.UUID(BUSINESS)])
    return path


def test_the_population_owns_its_users_and_businesses() -> None:
    population = build_population(random.Random(1), user_count=10, business_count=2)
    business_ids = {business.business_id for business in population.businesses}
    assert population.owner_ids() == set(population.user_ids) | business_ids


async def test_a_generated_and_ingested_world_passes_the_synthetic_check(
    databases: Databases, ingest_target: IngestTarget, tmp_path: Path
) -> None:
    # Every owner the world's rows name, deleted people included, is on its list.
    summary = await generate_world(databases.app, small_world())
    await ingest(ingest_target)
    owners_path = tmp_path / "synthetic_owners.json"
    record_owner_ids(owners_path, summary.owner_ids)
    require_only_synthetic(ingest_target.warehouse, owners_path)


def test_recording_owners_again_keeps_the_earlier_ones(owners_path: Path) -> None:
    record_owner_ids(owners_path, [uuid.UUID(STRANGER)])
    assert read_owner_ids(owners_path) == {USER, BUSINESS, STRANGER}


def test_a_warehouse_of_synthetic_owners_may_be_loaded(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path
) -> None:
    require_only_synthetic(warehouse, owners_path)


def test_a_request_by_an_unknown_person_refuses_the_load(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path
) -> None:
    warehouse.execute(
        "INSERT INTO raw_requests (request_id, user_id) VALUES (?, ?)",
        [str(uuid.uuid4()), STRANGER],
    )
    with pytest.raises(NotSyntheticError, match="only synthetic data"):
        require_only_synthetic(warehouse, owners_path)


def test_a_request_of_an_unknown_business_refuses_the_load(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path
) -> None:
    warehouse.execute(
        "INSERT INTO raw_requests (request_id, user_id, business_id) VALUES (?, ?, ?)",
        [str(uuid.uuid4()), USER, STRANGER],
    )
    with pytest.raises(NotSyntheticError):
        require_only_synthetic(warehouse, owners_path)


def test_a_deletion_of_an_unknown_owner_refuses_the_load(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path
) -> None:
    warehouse.execute(
        "INSERT INTO raw_deletions (deletion_id, owner_id) VALUES (?, ?)",
        [str(uuid.uuid4()), STRANGER],
    )
    with pytest.raises(NotSyntheticError):
        require_only_synthetic(warehouse, owners_path)


@pytest.mark.parametrize("table", ["raw_steps", "raw_feedback"])
def test_a_row_whose_request_is_missing_refuses_the_load(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path, table: str
) -> None:
    # The owner of a step or rating is known only through its request.
    warehouse.execute(f"UPDATE {table} SET request_id = ?", [str(uuid.uuid4())])
    with pytest.raises(NotSyntheticError):
        require_only_synthetic(warehouse, owners_path)


def test_a_warehouse_without_an_owner_list_is_refused(
    warehouse: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    with pytest.raises(NotSyntheticError, match="ava-pipeline generate"):
        require_only_synthetic(warehouse, tmp_path / "missing.json")


def test_the_refusal_never_counts_the_unknown_owners(
    warehouse: duckdb.DuckDBPyConnection, owners_path: Path
) -> None:
    # Two strangers: a count in the message would say "2", which describes real people.
    for _ in range(2):
        warehouse.execute(
            "INSERT INTO raw_requests (request_id, user_id) VALUES (?, ?)",
            [str(uuid.uuid4()), str(uuid.uuid4())],
        )
    with pytest.raises(NotSyntheticError) as refusal:
        require_only_synthetic(warehouse, owners_path)
    message = str(refusal.value).replace("D29", "")  # the decision's name is the only number
    assert not any(character.isdigit() for character in message)


def test_the_export_writes_every_raw_table_with_its_rows(
    warehouse: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    paths = export_raw_tables(warehouse, tmp_path)
    assert [path.stem for path in paths] == [
        "raw_requests", "raw_steps", "raw_feedback", "raw_price_fetches", "raw_deletions",
    ]  # fmt: skip
    assert pq.read_table(paths[0]).column("user_id").to_pylist() == [USER]  # pyright: ignore[reportUnknownMemberType]


class FakeJob:
    output_rows = 1

    def result(self) -> None:
        return None


class FakeClient:
    project = "sandbox-project"

    def __init__(self) -> None:
        self.loads: list[tuple[str, str]] = []

    def load_table_from_file(
        self, _file: object, table_id: str, job_config: bigquery.LoadJobConfig
    ) -> FakeJob:
        # google-cloud-bigquery leaves this property without a return type; it holds a
        # WriteDisposition, which is a str.
        disposition = str(job_config.write_disposition)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        self.loads.append((table_id, disposition))
        return FakeJob()


def test_each_raw_table_replaces_its_bigquery_copy(
    warehouse: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    client = FakeClient()
    loaded = load_raw_tables(warehouse, cast(bigquery.Client, client), "ava_raw", tmp_path)
    assert [table_id for table_id, _ in client.loads] == [
        f"sandbox-project.ava_raw.{table}" for table in loaded
    ]
    # Replace, never append: the sandbox has no DELETE, so a deleted owner's rows
    # leave BigQuery only because the next load replaces the whole table.
    assert {disposition for _, disposition in client.loads} == {
        bigquery.WriteDisposition.WRITE_TRUNCATE
    }


def _measures(rows: int, total: object) -> dict[str, Measure]:
    return {table: (rows, total) for table in FINGERPRINTS}


def _query_from(measures: dict[str, Measure]) -> Query:
    def run(sql: str) -> Measure:
        table = sql.rsplit(" ", 1)[-1].strip("`").rsplit(".", 1)[-1]
        return measures[table]

    return run


def test_warehouses_that_agree_compare_the_same() -> None:
    checks = compare_warehouses(
        _query_from(_measures(10, 1.0)), _query_from(_measures(10, 1.0 + 1e-12)), "p.d"
    )
    assert all(check.matches for check in checks)


def test_a_different_row_count_or_total_is_caught() -> None:
    other = _measures(10, 1.0) | {"mart_latency": (9, 1.0), "mart_cost": (10, 1.5)}
    checks = compare_warehouses(_query_from(_measures(10, 1.0)), _query_from(other), "p.d")
    assert {check.table for check in checks if not check.matches} == {"mart_latency", "mart_cost"}


def test_different_pseudonyms_are_caught() -> None:
    other = _measures(10, "a1") | {"dim_owner": (10, "b2")}
    checks = compare_warehouses(_query_from(_measures(10, "a1")), _query_from(other), "p.d")
    assert [check.table for check in checks if not check.matches] == ["dim_owner"]


def test_dbt_gets_the_bigquery_settings_it_cannot_read_from_dotenv() -> None:
    settings = BigQuerySettings(project="sandbox-project")
    assert settings.dbt_environment()["AVA_BIGQUERY_PROJECT"] == "sandbox-project"


def test_no_project_means_a_clear_error() -> None:
    with pytest.raises(RuntimeError, match="AVA_BIGQUERY_PROJECT"):
        BigQuerySettings(project=None).dbt_environment()
