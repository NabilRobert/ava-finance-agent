# The flow: one hour of data, from Yosan to the marts

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

```mermaid
flowchart LR
    gen["src/world/generate.py<br/>generate_world"] --> writer["src/ava/metadata/writer.py<br/>record_requests, record_steps,<br/>record_feedback, delete_owner_metadata"]
    writer --> pg[("Postgres: requests, steps,<br/>feedback, price_fetches, deletions")]
    pg -- "read-only login" --> lake["src/pipeline/ingest/run.py<br/>dlt: lake pipeline (Parquet)"]
    lake --> wh["src/pipeline/ingest/run.py<br/>dlt: warehouse pipeline (merge)"]
    wh --> del["src/pipeline/ingest/warehouse.py<br/>apply_all_deletions"]
    del --> duck[("DuckDB: raw_* tables")]
    duck --> dbt["transform/ (dbt build)<br/>staging, checks, intermediate"]
    dbt --> marts[("fct_*, dim_*, 9 marts")]
```

1. **Something happens in Yosan.** Yosan writes these rows as it runs; for the
   pipeline's tests and demos, the synthetic world stands in for it. `src/world/generate.py: generate_world`
   walks hour by hour. For each hour it asks `src/world/traffic.py:
   requests_in_hour` how many requests arrive, and `src/world/runs.py:
   simulate_run` plays each one out as steps: gate, cache, retrieval,
   the model (with retries), the grounding check. About 1 request in 12 is a
   holding draft or its ✅ instead (`src/world/holdings.py: simulate_holding_run`),
   with the same steps the real paths record, and the `assets_off` and
   `too_many_holdings` refusals. Each day also gets its price fetches, each half
   every 6 hours, sometimes from the backup, now and then failing
   (`src/world/prices.py`).
2. **Yosan records it.** Every row goes through `src/ava/metadata/writer.py`.
   `src/ava/metadata/records.py` checks each row first (a refusal needs a
   reason; only an attach has a document type). The tables themselves are
   in `src/ava/metadata/tables.py`, created by `migrations/versions/0001_metadata_tables.py`.
3. **The ingest starts** (`ava-pipeline ingest`, in `src/pipeline/cli.py`).
   `src/pipeline/ingest/run.py: ingest` runs two dlt pipelines (D45), each
   over the tables in order: requests, steps, feedback, price_fetches, then
   deletions. `price_fetches` names no one, so deletions and the nightly rewrite
   leave it alone (`OWNERLESS_TABLES` in `src/pipeline/ingest/sources.py`).
4. **Where to start reading.** Each dlt pipeline keeps its own cursor, the
   newest `updated_at` it has loaded, in its state under `data/dlt/`. The
   run reads from 15 minutes before it (the lookback, dlt's `lag`).
5. **Read the source, write the lake.** dlt's `sql_table` reads each table in
   one ordered, streamed query through the read-only role, and the lake
   pipeline writes Parquet files under `data/lake/<table>/date=<day>/`. A new
   column in Yosan's tables stops the run (`FROZEN_COLUMNS`), as the schema
   check always has.
6. **Load the warehouse from the lake.** The warehouse pipeline reads the lake
   files it hasn't loaded yet, only the ones dlt wrote (`DLT_FILES`: the
   compaction's rewritten files hold older copies of rows), and merges them
   into the `raw_*` tables on each key, the newest `updated_at` first. Each
   pipeline's cursor is saved with its load, so a failed load leaves it where
   it was.
7. **Apply the deletions.** `src/pipeline/ingest/warehouse.py:
   apply_all_deletions` re-applies every deletion row, in one transaction: a
   person's personal requests go, business ones stay with the id cleared. All
   of them each run, so a run that stopped before this step is caught up by
   the next.
8. **What was read.** `run.py` returns one `RunLog` per table (rows read,
   rows deleted), which the CLI prints and Dagster records with each raw
   table's materialization; dlt keeps its own log of loads (`_dlt_loads`).
9. **Build the marts.** `ava-pipeline run` then calls
   `src/pipeline/transform.py: build_marts`, which runs `dbt build` on the
   project in `transform/`:
   - `models/staging/` types the raw tables (`stg_requests`, …) and holds the
     **block checks** (`schema.yml`): unique ids, known statuses, a known
     schema version, no step without its request;
   - `models/intermediate/` works out each request's outcome once (attempts,
     cost, whether a retry rescued it);
   - `models/marts/` builds the facts (`fct_requests`, `fct_steps`), the
     dimensions (`dim_owner`, `dim_date`) and the 9 marts, one per morning
     question. `mart_price_freshness` answers the price questions (D53): per day
     and price group, the share of the day the latest worked price was at most 6
     hours old, and how many fetches were tried, worked and used the backup. Owners appear only as keyed pseudonyms (`macros/owner_key.sql`),
     and the build refuses without `AVA_OWNER_PSEUDONYM_KEY`;
   - the marts' **data tests** (`models/marts/schema.yml`): grain columns not
     null, rates between 0 and 1, costs and durations not negative
     (`tests/generic/is_between.sql`);
   - the **unit tests** (`models/unit_tests.yml`): each mart's and
     intermediate model's logic on a few fixed rows with answers worked out by
     hand (percentiles, retry and rescue rates, cache savings, the last error).
     They run in `build_marts`, so in the tests and CI; the hourly Dagster run
     skips them (`HOURLY_SKIPS` in `orchestration/assets.py`), since its data
     can't change them.

   If a block check fails, dbt skips everything downstream, so the marts
   keep their last good state.
10. **The dashboard.** `ava-pipeline export-dashboard`
    (`src/pipeline/dashboard_export.py: export_dashboard`) copies the 9 marts
    into `data/dashboard.duckdb`, in an older file format that Evidence's
    DuckDB can read. `dashboard/` builds pages from it: each page is
    Markdown with SQL (`dashboard/pages/*.md`) over one source per mart
    (`dashboard/sources/marts/*.sql`).
11. **Every step leaves a trace.** `src/pipeline/tracing.py: traced` wraps the
    run, each table, each page read and each page load in a span. With
    `OTEL_EXPORTER_OTLP_ENDPOINT` set, they go to agent-observability's viewer.

12. **Optionally, the same marts in BigQuery** (ADR-001, D29; steps in
    [docs/bigquery.md](../bigquery.md)). Only synthetic data goes there:

    ```mermaid
    flowchart LR
        gen["src/world/generate.py<br/>WorldSummary.owner_ids"] --> list[("data/synthetic_owners.json")]
        duck[("DuckDB: raw_* tables")] --> check["src/pipeline/synthetic_owners.py<br/>require_only_synthetic"]
        list --> check
        check --> load["src/pipeline/bigquery/load.py<br/>export_raw_tables, load_file"]
        load --> raw[("BigQuery: ava_raw")]
        raw --> dbt["dbt build --target bigquery"]
        dbt --> marts[("BigQuery: ava_marts")]
        marts --> compare["src/pipeline/bigquery/compare.py<br/>compare_warehouses"]
    ```

    - `ava-pipeline generate` (`src/pipeline/cli.py: generate`) saves every
      user and business id the world made up, with
      `src/pipeline/synthetic_owners.py: record_owner_ids`.
    - `ava-pipeline bigquery load` (`src/pipeline/bigquery/cli.py:
      load_command`) first runs `require_only_synthetic`: any owner not on
      the list, or any step or rating without its request, refuses the whole
      load. Then `load.py: export_raw_tables` writes each raw table to
      Parquet, and `load_file` loads it into the `ava_raw` dataset,
      replacing the table.
    - `ava-pipeline bigquery build` runs `dbt build --target bigquery`
      through `src/pipeline/transform.py: run_dbt`. The models are the same
      files; where the two dialects differ they call the macros in
      `transform/macros/portable.sql`.
    - `ava-pipeline bigquery compare` (`compare.py: compare_warehouses`)
      checks each table's row count and one total in both warehouses.
