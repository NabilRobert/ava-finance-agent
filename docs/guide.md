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

11. **Optionally, the same marts in BigQuery** (ADR-001, D29; steps in
    [docs/bigquery.md](bigquery.md)). Only synthetic data goes there:

    ```mermaid
    flowchart LR
        gen["world/generate.py<br/>WorldSummary.owner_ids"] --> list[("data/synthetic_owners.json")]
        duck[("DuckDB: raw_* tables")] --> check["pipeline/synthetic_owners.py<br/>require_only_synthetic"]
        list --> check
        check --> load["pipeline/bigquery/load.py<br/>export_raw_tables, load_file"]
        load --> raw[("BigQuery: ava_raw")]
        raw --> dbt["dbt build --target bigquery"]
        dbt --> marts[("BigQuery: ava_marts")]
        marts --> compare["pipeline/bigquery/compare.py<br/>compare_warehouses"]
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

## The flow inside Ava: attaching a file and asking a question

```mermaid
flowchart TD
    p9[Project 9] -- "X-Caller-Key, Idempotency-Key" --> api["ava/api.py"]
    api --> gates["ava/gates.py: admit (G1-G5)"]
    gates -- attach --> attach["ava/attach.py: check, shrink, encrypt, store"]
    gates -- ask --> prepare["ava/ask.py: prepare (cap, first row)"]
    prepare --> loop["ava/ask.py: answer_stream (PydanticAI)"]
    loop --> tools["ava/ask_tools.py: entries, help, photo ids"]
    loop --> ground["ava/grounding.py: check_grounding"]
    attach --> rec["ava/recording.py: Recorder -> metadata writer"]
    ground --> rec
```

1. **Every request passes the gates** in `src/ava/gates.py: admit`: the
   caller's key and an idempotency key (G1), the transaction's fields for an
   attach (G2), a known user who isn't being deleted (G3), membership of the
   business (G4), and last the idempotency lookup (G5). A refusal is recorded
   with its reason and returned with a matching HTTP status
   (`src/ava/api.py: REFUSAL_STATUS`).
2. **Attach** (`src/ava/attach.py: attach`) checks the file by its content
   (`src/ava/files.py: check_file`), shrinks an image to 1600 px WebP, seals
   it with the owner's data key (`src/ava/crypto.py`), writes the sealed file
   to the server's disk (`src/ava/file_store.py`, `AVA_FILES_DIR`) and its row
   to Postgres, and remembers the result under the idempotency key. If the
   row doesn't commit, the file is removed again.
3. **Ask** (`src/ava/ask.py`): `prepare` runs the gates and the spending cap
   (`src/ava/budget.py`) and writes the request as running; `answer_stream`
   runs the model with three tools that are locked to the asking owner,
   streams the words, then checks the citations
   (`src/ava/grounding.py`) and writes the final row and the spend.
   The tools run in-process (`src/ava/ask_tools.py`) or, when
   `AVA_TOOLS_URL` is set, in Ava's MCP server behind mcp-gateway
   (`src/ava/mcp_tools.py: gateway_toolset`). There each call carries a
   fresh owner token in `_meta`, and the gateway checks Ava's key, allows
   only the three tools, audits the call and scans the result for
   injection (config: `ops/gateway/ava-routes.example.yaml`).
4. **Every step is recorded** by `src/ava/recording.py: Recorder` into the
   metadata tables, which is what the pipeline ingests.
5. **Deleting an owner** (`src/ava/deletion.py`) refuses them at once, can be
   undone for 3 days, then removes files, entries, their key and metadata.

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
| Gate | One admission check a request must pass before Ava does any work (G1-G5) | `src/ava/gates.py` |
| Idempotency key | A key the caller sends with each request; a repeat returns the first result instead of doing the work twice | `gates.py: admit`, `idempotency_keys` |
| File store | The folder on Ava's server holding sealed attachment files, one per attachment id, owner-only permissions | `src/ava/file_store.py`, `AVA_FILES_DIR` |
| Crypto-shredding | Deleting an owner's data key, which makes every copy of their files unreadable, backups included | `src/ava/crypto.py`, `deletion.py` |
| Grace period | The 3 days after a deletion request when nothing is used and the user can undo it | `deletion.py: GRACE_PERIOD` |
| Grounded | An answer whose citations are all entries Ava actually retrieved | `src/ava/grounding.py` |
| Owner token | A signed, 60-second token in an MCP call's `_meta` naming whose data the tool may touch | `src/ava/delegation.py`, minted in `mcp_tools.py` |
| mcp-gateway | Arthur's security gateway in front of MCP servers: caller keys, allowed tools, an audit log and an injection check on every result | `ops/gateway/ava-routes.example.yaml` |
| Spending cap | The hard $3 limit on paid model calls (answers, question embeddings, `ava index-help`); each is refused once it is reached | `src/ava/budget.py` |
| BigQuery sandbox | Google's free BigQuery tier, with no card: 10 GB stored, 1 TB read a month, no INSERT or UPDATE, tables gone after 60 days | `docs/bigquery.md` |
| Load job | BigQuery reading a whole file into a table; free, and the only way in on the sandbox | `src/pipeline/bigquery/load.py: load_file` |
| Synthetic owner list | The ids the synthetic world made up; the BigQuery load accepts no other owner | `src/pipeline/synthetic_owners.py` |
| Partition, cluster | A table split by day so a query reads only the days it asks for (partition), and sorted inside by columns it often filters on (cluster) | `config` in `transform/models/marts/fct_requests.sql` |
| Adapter dispatch | dbt picking a macro's version for the database it runs on (`default__` for DuckDB, `bigquery__`) | `transform/macros/portable.sql` |
| Target | One of the dbt profile's warehouses: `local` (DuckDB) or `bigquery` | `transform/profiles.yml` |
| Terraform | Files that describe cloud resources; `terraform apply` makes the cloud match them | `ops/terraform/` |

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
- **Change a gate or add a refusal reason:** `src/ava/gates.py`, the reason in
  `vocabulary.py` with a migration, and its HTTP status in `api.py`.
- **Change what Ava's model may do:** its tools in `src/ava/ask_tools.py`
  (and the same ones over MCP in `src/ava/mcp_server.py`, with the client
  side in `mcp_tools.py` and the gateway's allow-list in
  `ops/gateway/ava-routes.example.yaml`), its instructions
  in `ask.py: SYSTEM_PROMPTS, RULES`.
- **Change the cap or the models:** `AVA_SPEND_CAP_USD`, `AVA_ANSWER_MODEL`,
  `AVA_EMBEDDING_MODEL` and `AVA_MODEL_BASE_URL` in `.env` (`AI_MODEL` and
  `SUMOPOD_BASE_URL` work as shorter names); a new model needs a price in `pricing.py`.
- **Change the real runs:** the people and entries in
  `src/world/ledgers.py`, the questions in `src/world/questions.py`, the
  run in `scripts/real_runs.py`.
- **Write SQL that DuckDB and BigQuery spell differently:** add a
  dispatched macro to `transform/macros/portable.sql` (a `default__` and a
  `bigquery__` version) and call it from the model; then check both
  targets, with `ava-pipeline transform` and `ava-pipeline bigquery build`.
- **Change BigQuery's datasets or location:** `ops/terraform/`, and the
  same names in `.env` (`AVA_BIGQUERY_*`, read by
  `src/pipeline/bigquery/settings.py`).
- **Compare another table in both warehouses:** add it to `FINGERPRINTS`
  in `src/pipeline/bigquery/compare.py`.
- **Change the help:** edit `src/ava/help/*.md`, then run `ava index-help`.
  Questions must be embedded by the same model as the index, so changing
  `AVA_EMBEDDING_MODEL` also means running `ava index-help` again.

## Traps

- **A caller can leave mid-answer.** The server then cancels the stream;
  `ask.py: answer_stream` still closes the request as failed (step error
  `cancelled`), or it would stay `running` for ever with its steps lost.
- **The OpenAI client retries on its own** unless told not to; it turned a
  12 s limit into about 40 s, so `models.py` sets `MODEL_CLIENT_RETRIES = 0`.
  PydanticAI wraps a timeout in `ModelAPIError`, so `ask.py` looks down the
  cause chain to label it `timeout`.
- **Back up `AVA_FILES_DIR` with the database.** The files live on the
  server's disk, not in Postgres (D18), so a database backup alone has rows
  without files. Restoring old files is safe: a deleted owner's are unreadable.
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
- **The model never chooses whose data it sees.** The owner travels in
  `AskDeps` (in-process) or a signed token in `_meta` (MCP), never in a tool
  argument a prompt could fill in.
- **Spend is kept apart from the metadata.** Deleting a person removes their
  metadata, so the cap reads `model_spend`, which holds no owner.
- **Idempotency is guarded twice.** The lookup in G5 saves work; the unique
  key on `idempotency_keys` is the real guarantee when two copies arrive at once.
- **Model retries are the OpenAI client's** (2 retries with backoff), so they
  don't yet show as numbered attempts in `steps`.
- **Percentiles are never averaged.** `mart_latency` computes p50 and p95
  from request rows; a two-hour p95 is not the mean of two hourly ones.
- **BigQuery's sandbox drops partitions older than 60 days**, at once, on
  load. Old synthetic days vanish from `fct_requests` there;
  `ava-pipeline bigquery compare` shows the gap.
- **dbt's `dateadd` and `datediff` cast to DATETIME on BigQuery,** and
  BigQuery won't compare a DATETIME with a TIMESTAMP. The portable macros
  use BigQuery's timestamp functions instead.
- **DuckDB's `countif` returns a DOUBLE.** Filtered counts are written
  `count(case when … then 1 end)`, a BIGINT on DuckDB and an INT64 on
  BigQuery.
- **dbt reads its profile from the process environment, not from `.env`.**
  `ava-pipeline bigquery build` passes the `AVA_BIGQUERY_*` settings to it
  (`settings.py: dbt_environment`).
