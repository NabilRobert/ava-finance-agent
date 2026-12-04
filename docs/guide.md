# Guide

A plain-English tour of the code, kept in step with it. The plan behind
every choice is in [docs/planning](planning/README.md).

## The flow: one hour of data, from Ava to the marts

```mermaid
flowchart LR
    gen["world/generate.py<br/>generate_world"] --> writer["ava/metadata/writer.py<br/>record_requests, record_steps,<br/>record_feedback, delete_owner_metadata"]
    writer --> pg[("Postgres: requests, steps,<br/>feedback, deletions")]
    pg -- "read-only login" --> extract["pipeline/ingest/extract.py<br/>fetch_page"]
    extract --> lake["pipeline/ingest/lake.py<br/>write_page (Parquet)"]
    lake --> wh["pipeline/ingest/warehouse.py<br/>upsert_page, apply_deletions,<br/>save_bookmark"]
    wh --> duck[("DuckDB: raw_* tables,<br/>ingest_state, ingest_runs")]
    duck --> dbt["transform/ (dbt build)<br/>staging, checks, intermediate"]
    dbt --> marts[("fct_*, dim_*, 8 marts")]
```

1. **Something happens in Ava.** Until Ava itself is built (slice 3), the
   synthetic world stands in for it. `src/world/generate.py: generate_world`
   walks hour by hour. For each hour it asks `src/world/traffic.py:
   requests_in_hour` how many requests arrive, and `src/world/runs.py:
   simulate_run` plays each one out as steps: gate, cache, retrieval,
   the model (with retries), the grounding check.
2. **Ava records it.** Every row goes through `src/ava/metadata/writer.py`.
   `src/ava/metadata/records.py` checks each row first (a refusal needs a
   reason; only an attach has a document type). The tables themselves are
   in `src/ava/metadata/tables.py`, created by `migrations/versions/0001_metadata_tables.py`.
3. **The ingest starts** (`ava-pipeline ingest`, in `src/pipeline/cli.py`).
   `src/pipeline/ingest/run.py: ingest` goes through the tables in order:
   requests, steps, feedback, then deletions.
4. **Where to start reading.** `src/pipeline/ingest/warehouse.py: read_bookmark`
   gives the newest `updated_at` already loaded. The run reads from 15
   minutes before it (the lookback).
5. **Read a page.** `src/pipeline/ingest/extract.py: fetch_page` reads up to
   5,000 rows in `(updated_at, key)` order, logging in with the read-only
   role.
6. **Write it to the lake.** `src/pipeline/ingest/lake.py: write_page` saves
   the page as a Parquet file under `data/lake/<table>/date=<day>/`.
7. **Load it, in one transaction.** `src/pipeline/ingest/run.py: _load_page`
   calls `upsert_page` (a copy replaces a stored row only if it is newer),
   then `apply_deletions` for the deletions table, then `save_bookmark`.
   All three commit together, so a crash leaves the bookmark where it was.
8. **Log the run.** `src/pipeline/ingest/warehouse.py: log_run` writes one row
   per table to `ingest_runs`: rows read, inserted, updated, deleted.
9. **Build the marts.** `ava-pipeline run` then calls
   `src/pipeline/transform.py: build_marts`, which runs `dbt build` on the
   project in `transform/`:
   - `models/staging/` types the raw tables (`stg_requests`, …) and holds the
     **block checks** (`schema.yml`): unique ids, known statuses, a known
     schema version, no step without its request;
   - `models/intermediate/` works out each request's outcome once (attempts,
     cost, whether a retry rescued it);
   - `models/marts/` builds the facts (`fct_requests`, `fct_steps`), the
     dimensions (`dim_owner`, `dim_date`) and the 8 marts, one per morning
     question.

   If a block check fails, dbt skips everything downstream, so the marts
   keep their last good state.
10. **Every step leaves a trace.** `src/pipeline/tracing.py: traced` wraps the
    run, each table, each page read and each page load in a span. With
    `OTEL_EXPORTER_OTLP_ENDPOINT` set, they go to agent-observability's viewer.

## Glossary

| Word | Meaning | In the code |
|---|---|---|
| Metadata | What happened to a request (kind, status, timings, tokens), never its content | `src/ava/metadata/tables.py` |
| Request id | A UUIDv7: an id that starts with the time, so ids sort by when they were made | `src/ava/ids.py: uuid7` |
| Schema version | A number on every row saying which shape it has; the warehouse refuses shapes it doesn't know | `SCHEMA_VERSION` in `tables.py` |
| Bookmark (watermark) | The newest `updated_at` the warehouse has loaded for a table; the next run starts there | `warehouse.py: read_bookmark, save_bookmark` |
| Lookback | The 15 minutes before the bookmark that every run re-reads, to catch rows committed a moment late | `run.py: LOOKBACK` |
| Keyset paging | Reading "after this `updated_at` and key" instead of "skip N rows", so rows with the same time are never skipped | `extract.py: fetch_page` |
| Upsert, only if newer | Insert new rows; replace a stored row only with a newer copy | `warehouse.py: upsert_page` |
| Lake | Parquet files holding every page the ingest read; the warehouse can be rebuilt from them | `lake.py` |
| Raw table | An exact copy of a source table in the warehouse (`raw_requests`, …) | `sources.py: raw_table_ddl` |
| Backfill | Re-reading a fixed time range; it never moves the bookmark | `run.py: backfill` |
| Deletion row | Ava's note that an owner's data was deleted; the ingest deletes its own copy from it | `writer.py: delete_owner_metadata`, `warehouse.py: apply_deletions` |
| Estimated cost | What the tokens would cost on a hosted model, in whole micro-dollars, from a written price list | `src/ava/pricing.py` |
| Burst hour | One hour with 10 times an average hour's requests (payday, quarter-end) | `src/world/traffic.py` |
| dbt layers | raw (exact copies) → staging (typed) → intermediate (worked out once) → marts (one per question) | `transform/models/` |
| Grain | What one row of a table stands for, such as "one row per day and reason" | the comment at the top of each mart |
| Block check | A dbt test that stops the marts from updating when it fails | `transform/models/staging/schema.yml` |
| Warn check | A dbt test that only warns: the hourly volume far from usual | `transform/tests/generic/hourly_volume_is_usual.sql` |
| Freshness | Fails when Ava's newest row is over 2 hours old | `transform/models/staging/sources.yml`, `ava-pipeline freshness` |
| Keyed pseudonym | An owner's id hashed with a secret key: the same owner always gets the same key, which can't be turned back into the id | `transform/macros/owner_key.sql` |
| Rule baseline | The simplest failure label, from the error type; the LLM classifier must beat it | `transform/seeds/rule_labels.csv` |
| Span | One timed step in a trace, with its attributes (rows, table, error type) | `src/pipeline/tracing.py` |

## Where to change things

- **Add a column to a metadata table:** edit `src/ava/metadata/tables.py`
  and `records.py`, raise `SCHEMA_VERSION`, then run `uv run alembic revision
  --autogenerate -m "..."`. The ingest picks up the column by itself.
- **Add a request kind, status, step or error:** edit
  `src/ava/metadata/vocabulary.py`, then add a migration that replaces the
  column's CHECK constraint (see `migrations/versions/0002_*.py`).
- **Change how much traffic the world has:** `WorldPlan` in
  `src/world/generate.py`. The rates of refusals, retries and failures are
  the constants at the top of `src/world/runs.py`.
- **Change the price list:** `src/ava/pricing.py`.
- **Change the page size or the lookback:** `PAGE_SIZE` in `extract.py`,
  `LOOKBACK` in `run.py`.
- **Add a table to the ingest:** add it to `INGEST_ORDER` in
  `src/pipeline/ingest/sources.py` (deletions must stay last).
- **Add a mart:** a new `.sql` file in `transform/models/marts/`, with its
  grain in the top comment and an entry in that folder's `schema.yml`.
- **Add a block check:** a test under the column in
  `transform/models/staging/schema.yml` (severity error is the default).
- **Change a failure label:** `transform/seeds/rule_labels.csv`.

## Traps

- **A deletion must move `updated_at` forward.** If it set an older time,
  the warehouse's "only if newer" rule would ignore it.
  `delete_owner_metadata` uses `greatest(updated_at + 1 µs, now)`.
- **A row committed later than 15 minutes after its `updated_at` is
  missed** by the incremental run. A backfill over that range catches it.
- **The lake can hold the same row twice** (the lookback re-reads, and a
  crash after writing a file re-writes it). Anything reading the lake keeps
  the newest copy of each key.
- **DuckDB reads `date=...` folders as a column** unless told not to:
  `upsert_page` passes `hive_partitioning = false`.
- **Days and hours must be UTC.** DuckDB otherwise uses the machine's time
  zone, so a laptop and CI would put the same request on different days.
  Both the ingest (`WAREHOUSE_CONFIG`) and dbt (`transform/profiles.yml`)
  set `TimeZone = UTC`.
- **dbt runs as a subprocess.** dbt-duckdb keeps its connection open inside
  a process, and DuckDB refuses a second connection with other settings.
- **Percentiles are never averaged.** `mart_latency` computes p50 and p95
  from request rows; a two-hour p95 is not the mean of two hourly ones.
