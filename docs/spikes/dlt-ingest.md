# Spike: the ingest on dlt (2026-12-07)

> **What the switch (D45) changed from this spike.** The warehouse step reads only the
> lake files dlt wrote (named after a numeric load id): the nightly compaction's
> rewritten files hold older copies of rows, which the spike's step would have read back
> over newer ones. dagster-dlt wasn't kept: Dagster's own multi-asset already gives dbt
> the `ava/raw_*` keys. The code now lives in `src/pipeline/ingest/run.py`. Measured on
> the switch, an hourly run peaks at about 340 MB (this spike measured 252 MB with less
> of the pipeline imported).

The question: can dlt replace the hand-built ingest (D14) without losing what it
guarantees, and at what cost? The spike's code was on branch `spike/dlt-ingest`: `src/pipeline/dlt_ingest.py`,
`tests/test_dlt_ingest.py` and `scripts/bench_dlt_spike.py`.

**Recommendation: switch, with the conditions at the end.** dlt keeps every pass bar
the tests check, and replaces about a third of the ingest package with a mature,
maintained tool. It costs 13 small dependencies, about 60 MB and 0.7 s more per hourly
run, and four traps that the code now works around and explains. What stays
hand-written is the project's own rules: the deletion semantics, the audit and the
lake compaction.

## How it's built

Two dlt pipelines, so the lake still comes first:

1. **Lake:** Postgres, through the read-only `ava_pipeline` login, into Parquet files at
   `lake/ava/<table>/date=<day>/`. dlt's `sql_table` reads each table after its cursor
   (`updated_at`) minus the 15-minute lookback (dlt's `lag`), in one ordered, streamed
   query.
2. **Warehouse:** the lake's new files into DuckDB's `raw_*` tables, merged on each
   table's key, with the newest `updated_at` winning within a load.
3. **Deletions** (ours): every row of `raw_deletions` is re-applied after each load with
   the existing `apply_deletions`.

dlt keeps each pipeline's cursor in its own state, written with the load it belongs to,
so the bookmark moves only when a load lands. A backfill passes a fixed window; dlt reads
that range and leaves the cursor alone.

## Lines

Code lines, without comments, docstrings or blank lines:

| | Code lines |
|---|---|
| Today's `src/pipeline/ingest/` | 521 |
| What dlt replaces: `run.py`, `extract.py`, `lake.py`, and the upsert, bookmark and run log in `warehouse.py` and the Arrow schema in `sources.py` | 285 |
| `dlt_ingest.py`, which replaces them | 113 |
| Kept as ours: `compaction.py` 100, `audit.py` 67, `apply_deletions`, the raw tables' DDL and column types | |

So the package shrinks by about 170 code lines, from 521 to about 350. The Dagster wiring
and the CLI's printout would change too, which the spike didn't rewrite (see "Not done").

## What still holds (each a passing test in `tests/test_dlt_ingest.py`)

| Pass bar | Test | How |
|---|---|---|
| Every source row lands | `test_every_source_row_lands_in_the_warehouse` | |
| A re-run changes nothing | `test_running_again_changes_nothing` | merge on the key |
| Backfill makes no duplicates, leaves the cursor | `test_backfilling_a_loaded_range_makes_no_duplicates` | fixed `initial_value` / `end_value` |
| An updated row replaces the old one | `test_an_updated_request_replaces_its_old_row` | merge, newest `updated_at` first |
| A row committed late, inside 15 minutes, is caught | `test_a_row_committed_late_within_the_lookback_is_caught` | `lag` |
| Rows sharing one `updated_at` are all read | `test_rows_sharing_one_updated_at_are_all_read` | one ordered query, not pages with OFFSET |
| A deleted person's personal rows go, business rows stay with the id cleared | `test_a_deleted_user_leaves_no_personal_rows` | our `apply_deletions` |
| The nightly rewrite and the audit work, audit at 0 | `test_the_nightly_rewrite_and_audit_work_on_the_dlt_lake` | `compaction.py` and `audit.py` unchanged, pointed at `lake/ava` |
| Only the read-only login reads the source (N4) | `test_only_the_read_only_login_reads_the_source` | same login, through psycopg |
| A new Ava column is refused, not loaded silently | `test_a_new_source_column_is_refused` | dlt's schema contract, columns frozen |
| The marts build from the dlt-loaded warehouse | `test_the_marts_build_from_a_dlt_loaded_warehouse` | `dbt build` passes |

One guarantee is weaker. Today a page's upsert, its deletions and the bookmark commit in
one DuckDB transaction. With dlt the load and its cursor commit together, but the
deletions run just after. If a run stopped between the two, a deleted owner's rows would
sit in the warehouse until the next run, which re-applies every deletion; the nightly
audit would also flag them. The lake rewrite and the 14-day promise are unaffected.

## Dagster

`dagster-dlt` turns each dlt resource into an asset. With a small translator the keys
are `ava/raw_requests`, `ava/raw_steps`, `ava/raw_feedback` and `ava/raw_deletions`,
exactly what dbt's sources depend on today, so the lineage into the marts carries over.
The two pipelines would be two `@dlt_assets` (lake, then warehouse).

One trap: `sql_table` connects to Postgres as soon as it's built, and Dagster builds it
while loading its definitions. Without `defer_table_reflect=True`, the code server
couldn't start while the database is down.

## Weight

- **Packages:** `dlt` 1.33.0 (Apache-2.0), `dagster-dlt` 0.29.31 (Apache-2.0), and
  `psycopg` 3 (LGPL-3.0, unmodified, which is fine; `pg8000`, BSD, would do if it
  ever matters), because dlt's SQL source is synchronous and the app uses asyncpg.
  13 new packages in all, all small: pendulum, simplejson, humanize and the like.
- **Telemetry:** dlt reports anonymous usage to its makers by default. The module
  turns it off (`RUNTIME__DLTHUB_TELEMETRY=false`) before dlt loads.
- **Time and memory**, on a synthetic week (seed 7, D14's baseline was about 3 s and
  230 MB), each in its own process, two runs each:

| | First load of the week | Next run, nothing new |
|---|---|---|
| Hand-built | 3.4–3.5 s, 263–274 MB | 1.1 s, 192–196 MB |
| dlt | 3.4–3.7 s, 387–389 MB | 1.9 s, 251–256 MB |

The server's pipeline container sits at 623 of 768 MiB (2026-12-07). An hourly run
with dlt peaks about 60 MB above today's; a rebuild from empty, about 115 MB above.

## Traps found (each handled in the code, with a comment)

1. **Reading Parquet as Python dicts:** dlt's `read_parquet` turns every row into a dict
   by default. The warehouse step took 21 s and 2 GB for a week. `use_pyarrow=True`
   passes Arrow batches straight through: 1.2 s, 372 MB.
2. **Columns that are all null in a load are never created:** `business_id`, before any
   business, so dbt's staging failed. The warehouse step now gets every column's type
   from Yosan's table definitions.
3. **Tables with no rows yet are never created:** dbt and the deletions need all four.
   The raw tables are created from Yosan's definitions before dlt loads, and dlt adopts
   them.
4. **Reflection when the source is built:** see Dagster above.

## What stays ours, and why

- **Deletions** (`apply_deletions`): "a person's personal requests go, their business
  ones stay with the id cleared" is Yosan's rule, not a merge strategy dlt has.
- **The nightly lake rewrite** (`compaction.py`) and **the deletion audit**
  (`audit.py`): they enforce the deletion promise on the lake. They read dlt's lake
  unchanged. A rewritten file is re-read by the warehouse step the next hour, which is
  harmless (the same rows merge again).
- **The raw tables' DDL and column types** (`sources.py`): traps 2 and 3 need them.

## Not done in the spike

- The Dagster assets and `ava-pipeline run` still call the hand-built ingest.
- **The ingest's traces:** today each table and page is a span (`fetch_page`,
  `load_page`, P9); dlt emits no OpenTelemetry. A switch would wrap each pipeline run
  in our own span, with per-table counts from dlt's load info. `tests/pipeline/test_tracing.py`
  would change with it.
- **`ingest_runs`:** dlt's own `_dlt_loads` table and load info would replace it in the
  CLI's printout and the Dagster metadata. `inserted` and `updated` merge into one
  "rows loaded" count.
- The 15 tests in `tests/pipeline/test_ingest.py` would move to the dlt version; most map one to
  one onto the tests above.

## If it goes ahead (D45)

1. A decision that succeeds D14: dlt for the lake and the warehouse, with deletions,
   compaction and the audit kept ours, and the options weighed (keep the hand-built
   ingest; Airbyte, too heavy for the shared server; dlt).
2. Keep the four trap fixes and their comments, and `defer_table_reflect`.
3. Wrap each pipeline run in a span, so the watcher and the trace viewer still see the
   ingest.
4. Watch the pipeline container's memory after the switch; raise the cap only if a
   rebuild from empty needs it.
