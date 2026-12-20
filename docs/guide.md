# Guide

A plain-English tour of the code, kept in step with it. The plan behind
every choice is in [docs/planning](planning/README.md).

## Contents

- [The flow: one hour of data, from Yosan to the marts](#the-flow-one-hour-of-data-from-yosan-to-the-marts)
- [The flow inside Yosan: attaching a file and asking a question](#the-flow-inside-yosan-attaching-a-file-and-asking-a-question)
- [The flow on a schedule: Dagster's hourly and nightly jobs](#the-flow-on-a-schedule-dagsters-hourly-and-nightly-jobs)
- [The flow of a trace: watching Yosan and the bot](#the-flow-of-a-trace-watching-yosan-and-the-bot)
- [The flow on Telegram: from "kopi 35rb" to a saved entry](#the-flow-on-telegram-from-kopi-35rb-to-a-saved-entry)
- [The flow on the web: signing in and listing entries](#the-flow-on-the-web-signing-in-and-listing-entries)
- [The flow of a conversation: one Ask thread on Telegram and the web](#the-flow-of-a-conversation-one-ask-thread-on-telegram-and-the-web)
- [The flow of the daily summary: one message a day, no model (D42)](#the-flow-of-the-daily-summary-one-message-a-day-no-model-d42)
- [The flow of the first setup: four buttons after approval (D43)](#the-flow-of-the-first-setup-four-buttons-after-approval-d43)
- [The flow of prices and net worth: Yosan v2's assets (slice A1)](#the-flow-of-prices-and-net-worth-yosan-v2s-assets-slice-a1)
- [The flow of assets on Telegram: from "emas 10 gram" to deleting them (slice A2)](#the-flow-of-assets-on-telegram-from-emas-10-gram-to-deleting-them-slice-a2)
- [The flow of assets on the web: the Add form and the drawer (slice A3)](#the-flow-of-assets-on-the-web-the-add-form-and-the-drawer-slice-a3)
- [The flow of a person's own asset kinds: from "+ Jenis baru" to a moved holding (D61)](#the-flow-of-a-persons-own-asset-kinds-from--jenis-baru-to-a-moved-holding-d61)
- [The flow of the Google Sheet: from a shared sheet to both tabs written (A6a, D62)](#the-flow-of-the-google-sheet-from-a-shared-sheet-to-both-tabs-written-a6a-d62)
- [The flow on WhatsApp: from "HUBUNGKAN 482913" to a saved entry (D69-D72)](#the-flow-on-whatsapp-from-hubungkan-482913-to-a-saved-entry-d69-d72)
- [Glossary](#glossary)
- [Where to change things](#where-to-change-things)
- [Traps](#traps)

## The flow: one hour of data, from Yosan to the marts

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

1. **Something happens in Yosan.** Until Yosan itself is built (slice 3), the
   synthetic world stands in for it. `src/world/generate.py: generate_world`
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
10. **Every step leaves a trace.** `src/pipeline/tracing.py: traced` wraps the
    run, each table, each page read and each page load in a span. With
    `OTEL_EXPORTER_OTLP_ENDPOINT` set, they go to agent-observability's viewer.

11. **Optionally, the same marts in BigQuery** (ADR-001, D29; steps in
    [docs/bigquery.md](bigquery.md)). Only synthetic data goes there:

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

## The flow inside Yosan: attaching a file and asking a question

```mermaid
flowchart TD
    p9["the bot, the web back end"] -- "X-Caller-Key, Idempotency-Key" --> api["src/ava/api.py"]
    api --> gates["src/ava/gates.py: admit (G1-G5)"]
    gates -- attach --> attach["src/ava/attach.py: check, shrink, encrypt, store"]
    gates -- ask --> lang["src/ava/languages.py: is_answer_language"]
    lang -- "en, id or ja" --> router["src/ava/ask_router.py: route_question (D64)"]
    lang -- "another language" --> refused["refused: unsupported_language, no model"]
    router -- "advice, secrets, off topic, about Yosan" --> fixed["src/ava/ask_routes.py: fixed_line, no model"]
    router -- "holdings, agent" --> prepare["src/ava/ask.py: prepare (cache, cap, load, first row)"]
    prepare -- hit --> cached["src/ava/answer_cache.py: the kept answer"]
    prepare -- miss --> loop["src/ava/ask.py: answer_stream (PydanticAI), in a model slot"]
    loop -- "holdings route" --> rows["src/ava/ask_routes.py: holdings_rows, then one call, no tools"]
    loop -- "agent" --> tools["src/ava/ask_tools.py: entries, holdings, help, photo ids"]
    loop --> ground["src/ava/grounding.py: check_grounding"]
    attach --> rec["src/ava/recording.py: Recorder -> metadata writer"]
    ground --> rec
```

1. **First, the caller's key.** `create_app` puts `caller_only`
   (`src/ava/api_shared.py`) on every router it includes, so every route but
   `/health` answers 401 without `X-Caller-Key`, before any work and without
   recording anything; a route added later is covered without a line of its own
   (`tests/test_caller_key.py` walks them all).
2. **Every request passes the gates** in `src/ava/gates.py: admit`: the
   caller's key again and an idempotency key (G1), the transaction's fields for an
   attach, in rupiah only (G2), a known user who isn't being deleted (G3), membership of the
   business (G4), and last the idempotency lookup (G5). The key is kept hashed
   with the person, ledger and kind of request (`gates.py: stored_key`), so two
   people sending the same key never get each other's result. The key also carries what
   it was sent for (`api_shared.py: _key_for_this_request`: method, path and body), so
   only the same request sent again gets the first result. A refusal is recorded
   with its reason and returned with a matching HTTP status
   (`src/ava/api_shared.py: REFUSAL_STATUS`). Before the gates, the request's
   body is checked (`src/ava/fields.py`): a NUL character in a name, a name of only
   spaces, an id past Postgres's bigint, an idempotency key over 200 characters, or
   an entry's day outside 1900 to 2100 (`BoundedDay`; a message's "1/1/0001" means
   today instead) is a 422, never a database error. Once G3 and G4 pass, `check_people`
   scopes the transaction to the request's owner
   (`src/ava/owner_scope.py: scope_to`): from then on Postgres shows Yosan only
   that owner's rows (row-level security, migration 0021).
3. **Attach** (`src/ava/api_receipts.py: attach_file` → `src/ava/attach.py: attach`)
   keeps the entry the file belongs to (`_keep_entry`): a new one counts against
   the person's entry limit, and one that exists must be the caller's own, in the
   scope they asked in, or the attach is refused as `entry_not_found` (404). While
   the files' disk has under 3 GB free, every receipt is refused as `overloaded`
   (503, `src/ava/receipt_room.py: check_disk`, D68). It
   then checks the file by its content
   (`src/ava/files.py: check_file`: photos up to 10 MB, PDFs up to 2 MB), turns an image upright as its EXIF says and
   shrinks it to 1600 px WebP in a worker thread (`shrink_image`, which refuses a
   photo cut off part way as `unsupported_file_type`), seals
   it with the owner's data key (`src/ava/crypto.py`), refuses it as `rate_limited` (429)
   if the owner kept over 50 MB of receipts in the last 24 hours (`check_quota`), writes
   the sealed file
   to the server's disk (`src/ava/file_store.py`, `AVA_FILES_DIR`) and its row
   to Postgres, and remembers the result under the idempotency key. If the
   row doesn't commit, the file is removed again; if the disk refuses the file,
   the request is recorded as failed and the caller gets a 503. Each app refuses
   an upload whose `Content-Length` is already past the limit before reading it
   (`src/ava/upload_limit.py`).
4. **Ask** (`src/ava/ask.py`): `prepare` runs the gates and the person's
   question limit, then checks the question's language
   (`src/ava/languages.py: is_answer_language`, D41). Yosan answers in English,
   Indonesian and Japanese only; a question clearly in another language is
   refused as `unsupported_language` (HTTP 422) before the cache or the model,
   so it costs nothing. Short messages always pass. The question's language is
   named in the model's instructions, so a jailbreak can't switch it. A question
   too short to tell ("aset saya?") takes the person's own language
   (`src/ava/owners.py: question_language`), and English only when none is saved. Kana marks
   a short question as Japanese; kanji alone doesn't, since Chinese uses the same characters.
   Then the router reads the question in code (`src/ava/ask_router.py:
   route_question`, D64), with phrase tables in three languages
   (`ask_router_phrases.py`). A question naming a user ID that isn't the asker's
   (`src/ava/other_accounts.py`), or asking for advice or a prediction, for secrets,
   about someone else's money, about something other than money, or what Yosan is,
   how she works or who made her, gets its fixed line in the question's language
   (`src/ava/ask_routes.py: fixed_line`). That needs no model: it skips the cache,
   the cap and the line, and is answered at once, follow-up or not. A follow-up's
   other questions (any question with earlier turns, which in Telegram is most of
   them, D37) and anything the router is unsure of go on as below. Then `prepare` looks in the
   answer cache (`src/ava/answer_cache.py: cache_key, find_answer`). The answer's language
   is part of the key, so changing languages never brings back an answer in the old one. A hit needs
   no model: `answer_stream` sends the kept answer at once and records a cache
   hit. On a miss, `prepare` checks the spending cap (`src/ava/budget.py`) and
   asks the load shedder for a place in line (`src/ava/load_shedding.py:
   LoadShedder.admit`); a question whose answer would land after the 15 s bar is
   refused as `overloaded`. It then writes the request as running. `answer_stream`
   waits for a free model slot (`Ticket.turn`), runs the model (one Agent built
   per run of Yosan, `src/ava/ask_agent.py`, capped at 6 model requests and 6
   tool calls by `ANSWER_LIMITS`) with four tools
   that are locked to the asking owner, streams the words, then checks the
   citations (`src/ava/grounding.py`), writes the final row and the spend, and
   keeps a grounded answer in the cache (`keep_answer`); that last part is in
   `src/ava/ask_record.py: conclude, finish_request`. A caller who leaves, while
   waiting for a slot or mid-answer, still gets their request closed as failed.
   The tools run in-process (`src/ava/ask_tools.py`) or, when
   `AVA_TOOLS_URL` is set, in Yosan's MCP server behind mcp-gateway
   (`src/ava/mcp_tools.py: gateway_toolset`). There each call carries a
   fresh owner token in `_meta`, and the gateway checks Yosan's key, allows
   only the four tools, audits the call and scans the result for
   injection (config: `ops/gateway/ava-routes.example.yaml`).
   The entries tool shows at most 50 entries (`src/ava/entries.py:
   find_entries`), newest first; for "my biggest expenses" the model sets
   `biggest_first`, so a busy month's biggest entries are never left out.
   It ranks within each currency, since ¥30.000 is a smaller number than
   Rp100.000 but worth far more.
   The fourth tool, `holdings_worth` (slice A4), gives the person's worth on a
   day, worked out by the worth function (`src/ava/ask_holdings.py:
   holdings_for_model`), only for a personal question with assets switched on,
   and only for a day from 1900 to 2100 (`fields.py: FIRST_DAY, LAST_DAY`; the
   API's `GET .../worth?day=` refuses others with a 422).
   A holdings question the router took (one holding's worth, the holdings list,
   what is owed) doesn't use the tool: `ask.py: _open_stream` looks the rows up
   first with the same call (`ask_routes.py: holdings_rows`), then the rows agent
   (`ask_agent.py: build_rows_agent`, no tools, `ROWS_LIMITS`: one request) writes
   the answer from them, sent under the question after `holdings_worth:`. A named
   holding must be one of the person's own (`is_held`); if it isn't, or assets are
   off, the question goes to the agent instead.
   The model quotes its lines and totals and cites each holding as
   `[holding:<id>]`; `note_holdings` keeps them for the grounding check and the
   numbers grader. Holdings, the assets switch (migration 0035's triggers) and
   the newest price fetch all change the cache key. Yosan never advises
   (`src/ava/advice.py`, D56): the instructions carry a fixed line in three
   languages, and the `no_advice` grader checks every answer.
5. **Every step is recorded** by `src/ava/recording.py: Recorder` into the
   metadata tables, which is what the pipeline ingests. Drafting and confirming
   share `src/ava/recorded.py: recorded_request` (gates, work and record in one
   transaction); a refusal is recorded by `recorded.py: refused`, a failure on
   Yosan's side by `recorded.py: failed`. Recorded are the four kinds of request
   Yosan measures: drafts, confirms, questions and attaches. Reads, and the
   owner's own bookkeeping (changing or deleting an entry or a receipt, dropping a
   draft, making a business), pass the same gates and get the same refusals, but
   aren't recorded: counting them would need new request kinds all through the
   pipeline. A request still `running` an hour after it began (its caller left
   before the answer started, or its stream broke) is closed as failed by the
   nightly `ava purge` (`src/ava/retention.py: close_stale_requests`).
6. **Deleting an owner** (`src/ava/deletion.py`) refuses them at once and clears
   their cached answers, can be undone for 3 days, then removes files, entries,
   the cache, their key and metadata. The deleted owner's kind and id go on the
   deletion list (`src/ava/deletion_list.py: export_deleted`), which is kept out
   of the backups and copied beside them, from where the Mac pulls it (D44); after a restore,
   `ava deletions-reapply` deletes them again (`reapply_deleted`).
   Whether a deletion is pending, and until when, is `GET /v1/deletions/{kind}/{id}`
   (`pending_deadline`); the web puts it on `/api/me` as `delete_after`, so Account shows
   the undo after a reload, and every other page sends the person there meanwhile
   (`web/src/App.vue: keepToAllowedPages`, `web/src/lib/deletion.ts`).

## The flow on a schedule: Dagster's hourly and nightly jobs

Dagster runs the pipeline (D7); `make dagster` starts it with its UI on
http://127.0.0.1:3000. The jobs are in `src/pipeline/orchestration/definitions.py`.
On the server it runs in two containers (`ops/deploy/compose.prod.yaml`):
`pipeline-code` holds the code and runs the jobs, and `pipeline`, the daemon, keeps
time and reaches it through `ops/dagster/workspace.yaml`.

```mermaid
flowchart LR
    subgraph hourly["hourly, at 5 past"]
        raw["assets.py: ava_raw_tables<br/>(the ingest)"] --> dbt["assets.py: ava_dbt_models<br/>(dbt build, tests as checks)"]
        dbt --> health["assets.py: pipeline_health<br/>(failure spike)"]
    end
    subgraph nightly["nightly, 03:00 Jakarta"]
        rewrite["assets.py: lake_rewrite<br/>(ingest/compaction.py)"] --> audit["assets.py: deletion_audit<br/>(ingest/audit.py)"]
    end
    hourly -- failed --> sensor["definitions.py: alert_on_failed_run"]
    nightly -- failed --> sensor
    sensor --> telegram["alerts.py: TelegramAlerts<br/>(the admin only)"]
    health --> telegram
```

1. **The ingest** (`assets.py: ava_raw_tables`) runs the same `ingest` as
   `ava-pipeline ingest`. Its assets are named `ava/raw_*`, the dbt sources'
   names, so Dagster draws the lineage from Yosan's tables to every mart.
2. **dbt** (`ava_dbt_models`) is dagster-dbt's `dbt build`: each model is an
   asset and each dbt test an asset check. A failed block check fails the step
   and skips what depends on it; a warn check is sent as an alert and the run
   carries on.
3. **The health check** (`pipeline_health`, with `health.py`) alerts when the
   newest hour fails at twice the 7-day normal. It doesn't alert on a quiet
   source: quiet hours are normal at night, and the heartbeats say whether Yosan
   is up (D26 addendum). `alerts.py: AlertLog` holds back a repeat of the same alert for
   4 hours.
4. **Retries** (`resources.py`): a lost connection, a timeout or a locked file
   retries 3 times, from 30 s and doubling; anything else (bad data, a failed
   check) fails at once (`retrying_only_self_healing`).
5. **Nightly**, `compaction.py: rewrite_lake` turns each closed day of the lake
   into one file without deleted owners' rows, and `audit.py: count_leftovers`
   counts what deletion should have removed; any count above 0 fails the run.
6. **A failed run**, after its retries, triggers `alert_on_failed_run`, which
   sends the admin one message naming the job, the failed steps and the error
   types (never an error's text). `ava-pipeline alert-test` sends one on purpose.

## The flow of a trace: watching Yosan and the bot

Yosan's API, the web back end and the bot send spans to agent-observability's viewer
when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (D26); the pipeline reads them back.

```mermaid
flowchart LR
    update["src/bot/telemetry.py: UpdateTracing<br/>(bot update span)"] -- traceparent --> request["src/ava/telemetry.py: TracingMiddleware<br/>(POST /v1/questions span)"]
    beats["src/ava/telemetry.py: heartbeat<br/>(every 15 minutes)"] --> viewer[("agent-observability's viewer")]
    update --> viewer
    request --> viewer
    viewer -- "Jaeger v3 API" --> watch["orchestration/watch.py<br/>(sensor, every 5 minutes)"]
    watch --> telegram["alerts.py: the admin only"]
```

1. **Each service sets up tracing once** with `src/ava/telemetry.py: configure_tracing`
   and its own name (`ava`, `ava-bot`, `ava-web`, `ava-pipeline`): in `src/ava/cli.py:
   serve`, `src/bot/app.py: run`, `src/web/app.py: run` and the pipeline's CLI. Each shuts the
   provider down on the way out, so the last spans are sent.
2. **A bot update** becomes a `bot update` span (`src/bot/telemetry.py: UpdateTracing`)
   with its kind and whether a handler took it (`src/bot/app.py: build_dispatcher` adds
   it). The bot's and the web's httpx clients send the trace to Yosan
   (`src/ava/telemetry.py: inject_trace_context`), so Yosan's request span joins it.
3. **An HTTP request** to Yosan or the web back end becomes one span named by its route
   template (`TracingMiddleware`, added by `instrument_app` in `src/ava/api.py: create_app`
   and `src/web/app.py: create_web_app`); a 5xx marks it as an error. Both apps turn
   FastAPI's own tracing off, since it records paths with ids in them.
4. **A heartbeat** span every 15 minutes says the service is up and its check passed
   (`heartbeat`, with `database_check` for Yosan, `TelegramHeartbeat` for the bot, and
   `src/web/app.py: ava_answers` for the web back end, which is healthy while Yosan answers).
   Each app's lifespan runs it.
5. **The watcher** (`orchestration/watch.py: find_problems`) reads each service's last
   45 minutes: no beat in that time is "down", 5 or more failed spans in the last 15
   minutes an error spike, and every service silent at once a viewer problem; `alert_changes` sends the admin new problems, repeats open ones every
   4 hours, and says when one is solved.

## The flow on Telegram: from "kopi 35rb" to a saved entry

The bot (`src/bot/`) is a client of Yosan's API, like the web app; it holds the
Telegram token and the caller key, never a model or database key. Both use
the same client, `src/ava_client`.

```mermaid
flowchart TD
    msg[Telegram message] --> who["src/bot/people.py: approved_user"]
    who -- agreement not accepted --> terms["src/bot/agreement.py: show_agreement<br/>summary + Accept / Decline"]
    terms -- Accept, new account --> admin["notice to the admin only, with Block<br/>src/bot/decisions.py"]
    who -- blocked --> silent[no reply]
    who -- approved --> draft["POST /v1/entries/drafts (src/ava/drafts.py)"]
    draft -- draft --> buttons["draft card: Save / Change amount / Change category / Change name / Don't save"]
    buttons -- a change --> change["PATCH /v1/entries/drafts/{id} (src/ava/draft_changes.py)<br/>nothing saved: the card again"]
    change --> buttons
    buttons -- ✅ --> confirm["POST .../confirm (src/ava/confirm.py): the entry is saved"]
    confirm -- photo waiting --> attach["POST /v1/attachments"]
    draft -- not an entry --> ask["POST /v1/questions, streamed (src/bot/answers.py)"]
```

Everything the bot says to a person is in their Telegram's language (D41):
`src/bot/replies.py: lines_for` reads the update's `language_code`
(`src/bot/language.py`) and picks the Japanese, Indonesian or English record of
lines (`src/bot/lines_ja.py`, `lines_id.py`, `lines_en.py`). Nothing is stored
for it. A question Yosan won't answer because of its language gets
`other_language` (`src/bot/answers.py: _final_text`).

1. **Who is writing** (`src/bot/people.py: approved_user`): every message asks
   Yosan for the user behind the Telegram account (`POST /v1/people/telegram`).
   Anyone who hasn't accepted the newest agreement sees its summary first,
   with Accept and Decline (`src/bot/agreement.py: show_agreement`, D35); Yosan
   keeps nothing about a newcomer until they tap Accept
   (`src/bot/buttons.py: on_accept`). Accepting registers them and lets them in at
   once (open sign-up, D78), and the bot tells the admin, only the admin, with a
   Block button (`src/bot/decisions.py: tell_admin_of_newcomer`); a blocked person
   gets no reply at all. The handlers only an approved person
   may reach (messages, photos, `/help`, `/web`, `/new`, `/summary`, a draft's
   buttons) sit on a router from `src/bot/approval.py`, whose middleware runs
   `approved_user` once after a handler's filters have picked it: one reply that
   says why, and no second handler tries. `/start`, `/delete`, `/undo` and the
   agreement and setup buttons stay outside it.
2. **A message** (`src/bot/handlers.py: on_text`) goes to Yosan as a draft. The
   rules (`src/ava/parsing`) read the amount (see "Inside the rules" below);
   the bot shows the draft as a card with buttons, or offers the amounts to
   choose from when one is unclear. `src/bot/layout.py: draft_card` lays it out:
   "Save it?" in bold, then the box (see step 4): the entry on one line, its
   name, date and time and amount in the same columns as an answer's list of entries
   (a long name carries on to the next line), then Spent or Income and the category.
   **The day and time** are the ones the message writes ("tgl 16 dec", "kemarin",
   "jam 19.30"; see "Inside the rules" below), else the person's today and now
   (`drafts.py: _when`, `owners.py: owner_now`).
   **The category** comes from `src/ava/categories.py: choose_category`, in
   this order: words the owner taught Yosan (`category_words`), the starter
   word lists (`parsing/keywords.py`), words 3 or more different people filed under
   the same built-in category (`src/ava/shared_words.py: shared_category`, D81;
   `ava purge` rebuilds them daily with `rebuild_shared_words`), a model's guess from
   the entry's name when none of those place a spending entry (`src/ava/categoriser.py`,
   its own `categorise` step, under the monthly budget, 6-second limit), then Lainnya
   (D31). Every shared word is a model call saved, so categorising gets cheaper as
   people teach Yosan.
   Every step chooses from the built-ins plus the owner's own categories (D60,
   `src/ava/custom_categories.py: choices_for`), with Lainnya kept last because the
   model's guess falls back to the last choice.
3. **A button** (`src/bot/buttons.py`) carries typed data, one aiogram
   `CallbackData` class per kind (`src/bot/button_data.py`), matched with
   `.filter()` in `buttons_router`; old buttons in chats still read. ✅ Save confirms and saves the entry;
   the changes before it are in `src/bot/draft_edits.py`. Change amount asks for the
   right amount first; Change name asks for the new name (`on_rename`, then
   `on_new_name`, which asks again for one over 200 characters and lets a command such
   as `/help` through); Change category shows the categories; picking one of an unclear
   amount's readings is a change too. Change category (`src/bot/own_categories.py`)
   lists the built-ins, the person's own (a button carries its place in a list kept per
   draft, as a long name won't fit Telegram's 64 bytes) and ➕ Kategori baru, which takes
   the next message as a new category's name (`on_category_name`). **A change
   never saves** (`draft_edits.py: _changed`): it goes to `PATCH /v1/entries/drafts/{id}`,
   which keeps it in the draft's `changes` beside the reading
   (`src/ava/draft_changes.py: change_draft`), and the card comes back as it now reads,
   with ✅ again. ✅ then saves the changes (`confirm.py: Corrections.over`); a category
   chosen is remembered for the owner's next entries (`confirm.py: _final_category` →
   `categories.py: remember_category`); Don't save drops the draft. The card then
   keeps the same box under a new heading, "✅ Saved · 14:32" or "Not saved"
   (`layout.py: saved_card`, `not_saved_card`). On the web the category is a picker on
   the draft, and ✏️ Change opens its name, amount, date and time
   (`web/src/components/DraftEditForm.vue`); each change comes back the same way. A
   photo sent with a
   caption is fetched from Telegram only now and attached to the new entry.
4. **A question** (anything that isn't an entry) is asked through
   `src/bot/answers.py: stream_answer`, which edits one message at most once a
   second as the words arrive. Each edit goes through
   `src/bot/formatting.py: answer_text`: the citation markers come out, and the
   model's markdown becomes Telegram formatting. It is sent as text plus
   entities, not HTML, so nothing needs escaping. The first paragraph keeps its
   bold; everything after it goes in **the box** (`src/bot/cell.py`): a
   monospace block whose every line is exactly `BLOCK_WIDTH` (55) wide, so every
   message is the same width, and wrapped text starts under its own column like
   a wrapped spreadsheet cell (a list line wraps under its text, not its `•`).
   Japanese characters take five thirds of a letter on a phone, so they are
   counted in threes and padded with Japanese-width spaces. Figures get one
   fixed template in the box (`src/bot/figures.py: laid_out`): Entry / Date /
   Amount columns, amounts on the right edge, the day short in the person's
   language ("3 Dec", "3 Des", "12/3"), with the year when it isn't this year.
   The model never writes entry rows: it writes
   `[[entries]]`, and Yosan's server fills in the entries its searches found as
   it streams (`src/ava/answer_tables.py: TableFiller`, in `ask.py: _generate`),
   each with its citation, so it saves the model's tokens and stays grounded.
   Totals by category come as `- Makan: Rp185.000` lines and get the same block
   without a header. A long name wraps inside its column, never cut; a markdown
   table gets the same look. While the answer is still arriving, a half-written
   citation, list line, table row or `**` is held back. An answer longer than one
   Telegram message (4,096 characters) loses the box's last lines to a note saying so
   (`src/bot/message_size.py: boxed_within_limit`), or Telegram would refuse the edit and
   the answer would stop half-shown, without its thumbs. The finished answer gets 👍
   and 👎 under it (`answers.py: rating_buttons`); a tap (`on_rate`) sends the thumb to
   `POST /v1/questions/{id}/feedback` (`src/ava/api_feedback.py`), which keeps it only
   for the person's own answered question in that scope
   (`src/ava/answer_feedback.py: rate_answer`), and the chosen thumb gets a tick. On the
   web, `components/ask/AnswerRating.vue` does the same under each answer through
   `/api/questions/{id}/feedback` (`web/src/lib/chat.ts: rate`), and the Ask thread
   brings the thumb back on reload (`src/ava/chat.py: read_thread`, `ratings_for`).
5. **The check before sending** (`src/bot/cell.py: sendable`): every message
   the bot sends or edits goes through it. `box_problems` lists any box line
   that isn't exactly `BLOCK_WIDTH` wide or whose Japanese isn't padded to
   threes; a message with a problem has its box laid out again (wrapped and
   padded, each line under its own indent) before it goes, and a warning is
   logged. `tests/test_message_shape.py` runs every kind of message, in all
   three languages, through the same check.
6. **Delete** (`/delete`, then a button) asks Yosan to delete the person, which
   stops everything at once; `/undo` keeps their data during the 3 days.
   It works without the newest agreement (`people.py: known_user`), since
   deleting is how consent is withdrawn (D35).
7. **An invite link** (`t.me/<bot>?start=join_<token>`, `handlers.py: _join`)
   asks to join the business behind it (`POST /v1/businesses/join`,
   `people.py: ask_to_join`); the person waits, and the admin is told. A
   newcomer accepts the agreement first; the token rides along in the Accept
   button's data, so accepting still joins.
8. **The admin's notice** (`src/bot/decisions.py: tell_admin_of_newcomer`, and
   `src/web/routes_agreement.py: accept` on the web) is sent once, when a newcomer
   accepts the agreement and so first exists in Yosan, built by `src/bot/replies.py: newcomer_notice`: their name,
   @username, Telegram id and Yosan user id (D23 addendum). Never an IP or device.

### Inside the rules: from "ramen ¥1200" to an amount and a currency

The rules are pure code: no database, no model. `src/ava/parsing/message.py`
reads a whole message, `amount.py` finds the amounts in it, and a labelled
corpus (`parsing/corpus/`) checks both.

```mermaid
flowchart TD
    text[message text] --> sens["drafts.py calls sensitive.py: looks_sensitive<br/>a card or account number: refused, never stored"]
    sens --> read["message.py: read_message"]
    read --> when["when.py: take_out_when<br/>dates.py: find_date, times.py: find_time"]
    when --> find["amount.py: find_amounts<br/>one pattern finds each amount and its marks"]
    find --> digits["numbers.py: number_readings<br/>what the dots and commas mean"]
    find --> words["spelled.py: number words and slang"]
    read --> labels["money_numbers.py: amounts_that_could_be_money<br/>drops dates, counts, title numbers"]
    read --> judge["message.py: _judge_money<br/>one amount? a currency Yosan reads?"]
    judge --> result["ParsedEntry (sure) or AmbiguousEntry (ask)<br/>amount_minor + currency"]
    result --> facade["message.py: parse_message<br/>today's callers: refuses yen"]
```

1. **The sensitive check** (`parsing/sensitive.py: looks_sensitive`) runs
   first, in `src/ava/drafts.py`, so a card number is refused whatever else the
   message says.
2. **The date and time come out first** (`parsing/when.py: take_out_when`, P6): a
   day with a month's name ("16 dec", "16 desember"), digits after "tgl" ("tgl 16/12")
   or with a year ("16/12/2026"), "tgl 16" alone, "kemarin" or "hari ini"
   (`dates.py: find_date`); and a time after "jam"/"pukul", with a colon, or with am/pm,
   pagi/siang/sore/malam saying which half of the day (`times.py: find_time`). Only
   forms that can't be money are read: a bare "1/2" or "19.30" stays in the text. The
   message has no year or month, so `SaidDate.on(today)` picks the nearest such day
   to the person's today. The entry's name then drops a leading beli, bayar or nonton
   ("nonton doomsday" is "doomsday", `message.py: name_from`); the category is still
   chosen from the whole description.
3. **Finding amounts** (`amount.py: find_amounts`): one regular expression
   finds each amount with its marks: `Rp`/`IDR`/`rupiah` before or after it, a
   yen mark (`¥`, `￥`, `yen`, `円`, `JPY`, any case, with or without a space),
   or rupiah shorthand (`rb`, `jt`, number words, slang). Each `FoundAmount`
   carries its `currency`: `JPY`, `IDR`, or `None` for plain digits. Shorthand
   with no mark is `IDR` with `is_currency_implied`, because the person never
   wrote the currency down.
4. **Reading the number** (`amount.py: _read_digits`, `_read_yen`): rupiah
   follows the Indonesian rules (`35rb`, `1,5jt`, a bare number under 1,000
   asks). A yen amount takes plain digits only, has no minimum, and stops at
   `MAX_ENTRY_YEN`; `35rb yen` asks, since `rb` is a rupiah word (D38, rule 2).
5. **Which numbers are money** (`money_numbers.py: amounts_that_could_be_money`):
   numbers that only label or count something are set aside first: after a label word
   ("tgl 25", "kamar 3", "part 2", "season 3"), before a measure ("5 kg"), an item
   count ("beli 2 kopi 50rb"), and a small number right before a last amount written
   in full ("dune part 2 86400", "iphone 15 rp12.000.000"), which belongs to the name.
   Next to shorthand ("iphone 15 10jt") the small number might be shorthand too, so
   that still asks.
6. **Judging the message** (`message.py: _judge_money`): another currency
   (`$`, `usd`, …) is refused, and so is a yen mark that sits on no amount
   ("makan¥1200"); several amounts ask.
7. **Two doors** (`message.py`): `read_message` returns the currency as read,
   and a person's own ledger uses it. `parse_message` is the rupiah-only reading
   a business ledger uses: it refuses anything about yen as a foreign currency.
8. **The home currency** (`parsing/home_currency.py: apply_home_currency`, called
   from `src/ava/drafts.py: _read_for_owner`, D39): plain digits take the person's
   home currency (`users.home_currency`, read by `src/ava/owners.py:
   owner_home_currency`). For a person whose home is yen, `kopi 500` becomes a
   ¥500 draft to confirm, a plain number over ¥10,000,000 is refused, and
   `makan 25rb` stays rupiah with `confirm_currency` on the draft, so the bot and
   the web say how it was read. Gate G2 lets yen into a person's own ledger only.

### Rupiah and yen side by side (D39)

- **Setting it:** the first setup after approval asks it (D43, `src/bot/setup.py`,
  `SetupScreen.vue`); anyone can change it on the web's Account page
  (`POST /api/home-currency` → `PUT /v1/people/{id}/home-currency`,
  `src/ava/api_currency.py`). Only new entries follow a change.
- **Showing it:** the bot writes `¥1,200` beside `Rp35.000` (`src/bot/replies.py:
  money`), and so does the web (`web/src/lib/money.ts`). Home, Entries and
  Insights show one currency's totals at a time, picked on the Rp / ¥ switch
  (`web/src/components/CurrencySwitch.vue`, `web/src/lib/currency.ts`); the two
  are never added together or converted.
- **Answering about it:** the answer model is told to keep rupiah and yen apart
  and write yen as `¥1,200` (`src/ava/ask_prompts.py`), and `graders.py:
  numbers_from_tools` checks yen figures as well as rupiah ones.

## The flow on the web: signing in and listing entries

Three pieces: the Vue app (`web/`) in the browser, the web back end
(`src/web/`, `uv run ava-web run`) on the server, and Yosan's API behind it.
The browser only ever talks to the web back end; the bot token, the caller
key and the admin key never leave the server.

```mermaid
flowchart TD
    button["web/src/components/SignIn.vue<br/>Telegram.Login.auth popup"] --> login["POST /api/login<br/>src/web/routes_account.py: login"]
    login --> check["src/web/login.py: verify_login<br/>signature (aiogram) + age"]
    check --> person["POST /v1/people/telegram<br/>known? (nothing stored for a newcomer)"]
    person -- newcomer --> agree["src/web/routes_agreement.py: accept<br/>registered + accepted, admin told"]
    person -- known --> cookie["src/web/sessions.py: start_session<br/>signed HTTP-only cookie + CSRF token"]
    agree --> cookie
    email["web/src/components/signin/EmailStart.vue<br/>email + TurnstileBox (once switched on, D82)"] --> code["POST /api/login/email/code<br/>src/web/routes_email.py"]
    code --> codepage["web/src/components/signin/EmailCode.vue<br/>CodeInput"]
    codepage --> emaillogin["POST /api/login/email<br/>src/ava/email_accounts.py: sign_in_by_email"]
    emaillogin --> cookie
    cookie --> list["GET /api/entries<br/>src/web/routes_entries.py"]
    list --> ava["GET /v1/entries<br/>src/ava/api_entries.py: list_entries"]
    ava --> gates["src/ava/gates.py: check_people (G3, G4)"] --> rows[("ledger_entries")]
```

1. **Sign in** (`web/src/components/SignIn.vue`): Telegram's own script opens
   its login popup and hands back the person's id, name and `auth_date`,
   signed with a key made from the bot's token.
2. **Check it** (`src/web/login.py: verify_login`): aiogram's
   `check_signature` checks every field, and the data must be under an hour
   old. Then Yosan gives the user for that Telegram account. A newcomer isn't
   registered yet: their verified login waits in the cookie alone
   (`sessions.py: start_newcomer_session`) until they accept the agreement
   (step 16).
   **Or a link from the bot (D30, D77):** `/web` in Telegram (`src/bot/handlers.py:
   on_web`) asks Yosan for a one-time token and a 6-digit code
   (`src/ava/web_signin.py: create_signin_token`, 5 minutes, one per person) and
   sends `<AVA_WEB_URL>/#signin=<token>` with the code under it, no link preview.
   The link alone signs nobody in. The page reads the token
   (`web/src/lib/signin.ts`) and opens `web/src/components/signin/LinkSignIn.vue`,
   which asks `POST /api/login/link/preview` whose link it is and its limits (code
   length, minutes, tries left), so none is typed into the page. The person types
   the code into `CodeInput.vue`; a full code posts `POST /api/login/link` →
   `redeem_signin_token`. A wrong code costs a try (401 with the tries left); the
   fifth, a used link or an expired one shows LinkGone (410) with the way to a new
   link. It works on localhost, where Telegram's button doesn't.
   **Or an email, for an account that already has one (D74, D92):** the routes are in
   `src/web/routes_email.py`. Email never opens an account. Asking
   for a code (`POST /api/login/email/code`) first passes Cloudflare Turnstile
   (`src/web/turnstile.py`, which refuses when its check can't be made), then Yosan
   (`src/ava/api_email.py`) checks the address (`email_address.py: checked_email`),
   keys it so Gmail's dots and `+tags` count as one inbox (`email_key`), and keeps
   only a keyed hash of a 6-digit code (`email_codes.py: issue_email_code`: 5
   minutes, 5 tries, 3 codes per inbox per 15 minutes). The code is committed first,
   then Yosan looks the inbox up (`email_accounts.py: account_of`). Every address gets
   the same 202, but only an inbox on an account is sent the code, in a background task
   after the answer (`api_email.py: _send_after_answering`), so neither the answer nor
   its time says whether the email is known, and an unknown one costs no email. The
   email goes out through `AvaState.email_sender` with no transaction open:
   `resend_sender.py: ResendSender`, one plain-text POST to Resend with a 5-second
   timeout, in the page's language (`email_words.py`). A refused sign-in code (any 4xx,
   or no connection) stays counted and only the log says so: giving it back would let a
   known inbox ask more often than an unknown one, which tells them apart (bug 80).
   Account's add-email, which is signed in and says "try later", takes a refused code
   back and puts back the one it replaced, whose email may still arrive
   (`email_codes.py: withdraw_email_code`, bug 67). A timeout after sending keeps the
   code, since the email may have arrived (D86). Until
   `RESEND_API_KEY` and `AVA_EMAIL_FROM` are set there is no sender, and asking
   answers 503 for every address. The code signs into the account its inbox is on
   (`email_accounts.py: sign_in_by_email`); for an inbox on none it reads like a used
   code (410) and nobody is created. A password is
   optional (`passwords.py`: Argon2id, OWASP's lighter profile, hashed on its own two
   threads so sign-ins can't fill the server's memory or hold up receipt writes; 10
   characters or more). `POST /api/login/password` passes Turnstile first, like a code
   request. Five wrong ones in 15 minutes pause it until an email code is used, and a
   paused password answers exactly like a wrong one (bug 63). Every answer says the
   same thing whether or not an address has an account. **Forgot password (D92):**
   "Lupa kata sandi?" in `signin/EmailStart.vue` asks for the same sign-in code, and
   `signin/EmailCode.vue` opens in its reset way (`isReset`) with a new-password field.
   `POST /api/login/password-reset` → `api_email.py: reset_password` →
   `email_accounts.py: reset_password_by_email` sets the password, ends every web session
   (`web_sessions.py: session_cut_off`), lifts a pause and signs this browser in; the web
   then sends `signin_notice.py: send_password_changed_notice`, as it does when a
   password is set or changed on Account. Its "Not me" (`bot/signin.py: NotMePassword`)
   calls `POST /v1/people/{id}/password/not-me` (`ava/password_notices.py:
   remove_password_after_not_me`): every session ends and the password goes, the email
   stays. A WhatsApp-only person's notice waits for their next reply
   (`queue_password_notice`, read with `take_password_notice`).
   **The email screens (D82):** the page shows them only when `/api/me` says
   `email_signin`, which is true once `EMAIL_SIGNIN_ON` is set and a Turnstile site key
   exists (`src/web/routes_account.py: me`; the page reads it with
   `web/src/lib/emailSignin.ts: emailSiteKeyOf`). Until then the page shows only
   Telegram and the /web link, and the email routes answer 404 before anything else
   runs (`src/web/routes_email.py: email_signin_on`). When on, `SignIn.vue` puts
   `signin/EmailStart.vue` first: `EmailField.vue`, then "Lanjut dengan email", which
   asks for a code through `web/src/lib/useCodeRequest.ts` (it holds Turnstile's token,
   resets the widget after each send, and holds the button for the minutes a 429
   gives). `TurnstileBox.vue` loads Cloudflare's script only then
   (`web/src/lib/turnstile.ts`), and the CSP allows challenges.cloudflare.com
   (`src/web/app.py`). "Pakai kata sandi" swaps in `PasswordField.vue`, which sends
   Turnstile's token too; a wrong (or paused) password points to an email code. When
   the sender refuses Account's add-email code for now (Resend's daily quota, reason
   `sending_paused`), Ava takes the code back and the page says to try later (D85, D86).
   `signin/EmailCode.vue` says a code was sent "if this email is on a Yosan account"
   (`email.code.sentIfKnown`), takes the code, says
   the tries a wrong one leaves, offers a new code when one is gone (410, or no tries
   left) and lets one be sent again after `RESEND_WAIT_SECONDS`. Every refusal's words
   come from `emailSignin.ts: emailFailureMessage`, by status.
   **Connect Telegram (D73):** an email account opened before D92 stays pending until it
   has a chat; nothing new reaches this.
   `POST /api/account/telegram` gets a 5-minute token (`src/ava/chat_connect.py`) and
   the page opens `t.me/<bot>?start=connect_<token>`. The bot
   (`src/bot/connect_chat.py`) asks "Connect this Telegram to r***@gmail.com?";
   Connect links the account, lets it in, tells the admin with Block, and starts
   the first setup. A Telegram that already has its own account is refused (no
   merging in 2.2). One that never connects is deleted 7 days after it was opened or
   last accepted the agreement, by the daily purge (`src/ava/unconnected.py`).
   On the page (`App.vue`), a pending account with `has_telegram` false sees
   `signin/ConnectTelegram.vue` instead of the waiting note. Once the link is opened it
   asks `/api/me` every `CHECK_EVERY_MS` until the account is let in, then shows whose
   Telegram it is. Only the bot sees a refusal and says it there; on the page the link
   runs out and a new one can be made (D83).
   **Afterwards, on Account:** `account/SignInSecurity.vue` reads
   `GET /api/account/sign-in-ways` (email, password set or not, the password's minimum,
   Telegram, the email clause's version, and whether the email may be removed). While
   email is on it adds or changes the email (`account/EmailChange.vue`: the email clause
   with a link to the terms, then `POST /api/account/email/code` with the version shown,
   then the code to `POST /api/account/email`, which records the clause:
   `src/ava/api_account_email.py: add_email`, `email_terms.py: accept_email_terms`),
   removes it while Telegram or WhatsApp is another way in (`account/EmailRemove.vue`:
   `DELETE /api/account/email`, which takes the password too and signs other browsers
   out), and sets a password
   (`account/PasswordForm.vue`: `PUT /api/account/password`, which signs other browsers
   out and gives this one a fresh CSRF token). It always offers "sign out on every
   device" (`POST /api/sessions/end`). Home's `home/AddEmailCard.vue` asks an account
   with no email to add one, until this browser says "Nanti".
3. **The session** (`src/web/sessions.py: start_session`): a signed,
   HTTP-only cookie holds Yosan's user id, the Telegram id (none yet for an email
   account) and a CSRF token. It is stamped with `session_from`, which Yosan sends
   with every sign-in, so a session started in the same second as a password change
   still counts as after it (`web_signin.py: signed_in_person`).
   `GET /api/me` tells the page who is signed in and hands it the token;
   every change sends it back in `X-CSRF-Token`.
4. **A request** (`src/web/routes_entries.py`): each route is Yosan's route
   for the signed-in person. The user id comes from the cookie, never from
   the browser; a business id may come from the browser, and Yosan's gates
   check the person is an approved member (G4).
5. **Yosan answers** (`src/ava/api_entries.py: list_entries`): reads run G3
   and G4 (`api_shared.py: refusal_of`) and record nothing. The answer,
   status code and all, goes back to the browser (`src/web/state.py: forwarded`).
   When Yosan can't be reached the browser gets a 503 (`src/web/app.py:
   _ava_unreachable`), and when it answers a call the route expected to succeed
   with an error, a 502 (`_ava_failed`), each with a sentence to show. A question's
   stream that breaks once it has begun ends with an `error` line instead
   (`routes_entries.py: ask`).
6. **The admin console** (`web/src/pages/AdminPage.vue`,
   `src/web/routes_business.py`) opens only for the admin's Telegram id,
   and only those requests carry the admin key to Yosan's approval routes
   (`src/ava/api_people.py`).
7. **The pages** (`web/src/lib/pages.ts`): one list of every page, its
   address, icon and who may open it. `web/src/router.ts` builds the routes
   from it; `web/src/layout/AppShell.vue` draws the desktop sidebar
   (`SideNav.vue`) and the phone's bottom bar (`BottomNav.vue`: Home, Catatan,
   Ask as the round button in the middle, Wawasan, More) from it; `App.vue` sends anyone who opens a page they
   may not to Home, or a waiting admin to Admin. The web back end answers
   any page address with the app's `index.html` (`src/web/app.py: PageFiles`),
   so reloading `/entries` works. The browser asks for `index.html` again on
   every visit (`no-cache`), so it never runs an old build after a deploy;
   the built files in `assets/` are named by their content and kept for good.
8. **The look** (the redesign's boards, D50): four themes in one set of components.
   Every component reads token names (`--page`, `--card`, `--sunk`, `--ink`,
   `--muted`, `--line`, `--color-brand`, `--color-plum` for the accent, the six
   `--cat-*-tint` and `--cat-*-ink` pairs, `--shadow-card` and so on), never a
   colour of its own. Each theme gives them values, light and dark:
   **MOT** (navy, crimson and gold on cream), **DUN** (spice and
   sand, wind ripples that drift), **DDO** (cloak green and clasp gold buttons,
   glow green for Belanja, red only for spending; Doom's masks drift, from `web/scripts/ddo_mask.py`) and
   **FF4** (sky blue, deep blue and orange, stars that sparkle; the default,
   `preferences.ts: DEFAULT_STYLE`). The theme
   files `web/src/theme-<name>.css` are generated from one table,
   `web/scripts/make_themes.py`; `web/tests/contrast.test.ts` checks every
   text pairing in every theme and mode against WCAG AA. MOT is bundled as the
   fallback; the others load when shown (`web/src/lib/themes.ts: loadStyle`), as do English
   and Japanese (`web/src/i18n/index.ts: loadLanguage`), so a first visit loads
   less. Account picks the theme (`components/account/StyleRow.vue`, which
   sets `data-style` on `<html>` and remembers it; opening the app only shows
   the saved theme or the default, so a browser nobody picked for follows a new
   default) and light or dark (`data-theme`;
   `web/src/lib/preferences.ts`). Each theme has its fonts (display, label,
   wordmark) and its tile, drawn as inline SVG: the page sits on the tile and
   the brand card (`bg-pattern-brand`, `web/src/pattern.css`) on a stronger
   copy. Buttons are `btn` with `btn-primary`, `btn-plum`, `btn-quiet` or
   `btn-danger`; `card`, `field`, `chip` and `kicker` are the other shared
   shapes (`style.css`). Each category has one colour and icon
   (`web/src/lib/categories.ts: lookOf`).
   **Home** (`web/src/pages/HomePage.vue`) follows the boards Main,
   BusinessHome and Desktop. On a phone the brand header leads
   (`components/home/HomeHero.vue`, its row `GreetingRow.vue`, the bell opening
   What's new): personal shows what's left this month rolling in
   (`HomeLeftover.vue`, `OdometerAmount.vue`), the income and spending tiles and
   the band to Wawasan (`HomePhoneTop.vue`, `InsightNudge.vue`), then the button
   to add an entry (the bottom bar has none); a business shows the period switch
   and its card inside the header, and the same band under its shortcuts. The
   band reads "new insights" when the month compares with the last, else a
   plain invitation (`hasNews`). The newest entries
   are grouped by day (`EntryRows` `byDay`, `lib/dates.ts: dayHeading`). Below
   them, on a phone as on a desktop, come the charts: where the money went
   (`CategoryDonut.vue`), the twelve months as bars or a line (`HomeYear.vue`,
   `charts/TrendChart.vue`) and this month's pace against last month
   (`HomePace.vue`, `charts/PaceChart.vue`, whose `compact` shape fits a phone,
   from `lib/chart.ts: runningTotals`
   over `GET /api/entries/totals` by day).
   **Catatan** (`web/src/pages/EntriesPage.vue`) lists any span: the filters
   (`components/entries/EntryFilters.vue`) give a desktop the range button
   (`range/RangePicker.vue`, no bar choice) and a phone a month button, and the
   page reads `GET /api/entries` for that span (`lib/entries.ts: loadRange`).
   "Every month" starts at the oldest entry's day. The search box
   (`components/SearchBox.vue`) narrows the rows loaded to those whose name or
   category holds every typed word (`lib/entrySearch.ts: matchesSearch`),
   once typing pauses for a second (`SEARCH_PAUSE_MS`; Enter searches at once).
   While it waits, the rows blur and a magnifier circles over them; once it
   has run, a check shows when entries matched or an X when none did, for a
   moment, before the rows come back sharp (`components/SearchingBadge.vue`,
   `lib/searchBadge.ts`; `.search-orbit` and `.searching` in
   `web/src/motion.css`, still with reduced motion).
   The column headers narrow and order the rows loaded, through
   `entries/FilterableHeader.vue` in both tables: Date opens the order (newest
   or oldest first) and the span itself (`entries/DateFilter.vue`; the same
   span as the range button, so it reloads), Category and Receipt a checklist
   (`components/ColumnFilter.vue`; several can be ticked), and Amount a range
   and an order (`entries/AmountFilter.vue`; the range is in the currency on
   the Rp / ¥ switch). Each opens its panel through
   `components/HeaderPopover.vue`. Which rows pass and in what order is
   `lib/columnFilters.ts: passes, inOrder`. The headers' choices reach the
   rows half a second after the last change (`lib/settled.ts`), so quick
   ticks land as one: three dots pulse while they rest, then the check or
   X shows as for the search. An empty
   span shows `EmptyState.vue`, and so does a filter that matches nothing, with
   "Clear filters"; a failed load shows `ErrorState.vue` over a greyed table.
   **Wawasan** (`web/src/pages/InsightsPage.vue`) shows any span: the chart
   (`components/insights/SpanChart.vue`) has its own Hari/Bulan/Tahun switch,
   which moves the span so the bars read at that grain
   (`lib/dateRange.ts: rangeForGrain`; by year, everything since the first
   entry). Its data loads through `lib/spanChart.ts: useSpanChart`.
   **Usaha** (`pages/BusinessesPage.vue`): the admin makes a business on the
   brand card (`components/businesses/BusinessCreate.vue`), the rows show each
   business with the person's place in it (`BusinessRow.vue`,
   `lib/businessLook.ts`) and an owner's invite link (`InviteLink.vue`).
   **Aset** (`pages/AssetsPage.vue`, D51–D58): listed in the sidebar and under More
   only once assets are switched on (`lib/pages.ts: listedFor`, the choice in
   `lib/assets.ts: assetsState`); before that More, Account and the page's own address
   offer the notice (`components/assets/AssetsOptIn.vue`). The page reads
   `/api/assets/worth` and `/history` (`lib/assetsPage.ts`) and shows the net worth
   card, the share of each kind, the month-end line and the holdings
   (`components/assets/AssetsOverview.vue`); its words come from `lib/holdingLines.ts`,
   `lib/holdingUnits.ts` and `lib/worthHistory.ts`, never from sums of its own. "Tambah"
   opens `AddHoldingSheet.vue` (checks in `lib/holdingForm.ts`), a row opens
   `HoldingDrawer.vue`, and switching off with delete walks `AssetsDeleteSheet.vue`
   (`lib/holdingDeletion.ts`) from Account's `AssetsAccountSection.vue`.
   **Admin** (`pages/AdminPage.vue`, state in `lib/approvals.ts`): the new
   businesses waiting (people need no approval since D78; the page is redrawn
   from the sign-in boards), the count (`components/admin/PendingHero.vue`), the queue (`ApprovalList.vue`,
   where a decision Ava refused keeps its row with "Coba lagi"), the people
   approved, and on a desktop the graders and Proses Yosan's last 7 days.
   **Proses Yosan** (`pages/ActivityPage.vue`): the filters
   (`components/admin/ActivityFilters.vue`), people as cards, the stories
   (`RequestRow.vue`), and a story in full (`RequestStory.vue`), opened in its
   card on a phone and in a panel beside the list on a desktop
   (`RequestPanel.vue`); what a story says about itself is
   `lib/requestFacts.ts`. Anything Yosan couldn't do is said on the boards'
   alert note (`components/ProblemNote.vue`).
9. **The words** (`web/src/i18n/`): Indonesian first, then English and
   Japanese as the switch (vue-i18n, D41). Each language has three files: `id/app.ts` (navigation, the
   frame, buttons, drafts, sign-in), `id/pages.ts` (each page's words) and
   `id/records.ts` (the edit drawer, category menu and receipt viewer); the
   `en/` and `ja/` files are typed against them, so a missing key
   fails the type check. `switchLang` changes the language and remembers it
   in this browser. Dates and numbers format with `LOCALES` in
   `web/src/lib/preferences.ts`. Japanese is set by the `:lang(ja)` rules in
   `style.css`: a Mincho serif, phrase line breaks, no italics. A failed call is worded by
   `web/src/lib/failure.ts: failureMessage`.
10. **The motion** (`web/src/motion.css`, `chart-motion.css`, `interaction.css`,
    `drawer.css`): the redesign's boards. Every control answers a press (it sinks and a
    ripple spreads) and, with a mouse, a hover (`interaction.css`). Charts grow and draw
    in, and move to a new state rather than jumping: a hidden category's slice shrinks,
    Batang/Garis replays, a picked bar recolours (`chart-motion.css`). A chart with
    more than one thing drawn has a legend (`charts/ChartLegend.vue`, `lib/legend.ts`)
    naming each colour or line; tapping a name hides that series: its bars sink and the
    rest widen and rescale, a line fades, and the name is struck through. Totals load as
    rolling zeros and roll to the real figure (`OdometerAmount.vue` `isLoading`,
    `lib/money.ts: loadingAmount`). A new filter or span loads quietly: what's shown
    stays, dimmed (`refreshing`), until the new figures arrive, so a page never looks
    reloaded; Catatan's rows then fade in or slide into place (Vue's `TransitionGroup`,
    `close-gap-*`). Arriving on
    a page, each block rises in 50ms after the one before (`pg-rise`); on a phone a page
    reached from More slides in from the right (`pg-push`, `main[data-push]` in
    `AppShell.vue`), and Ask, whose text box is fixed inside, only fades (`data-still`).
    Sheets rise and drawers slide in (`drawer.css`). Big figures roll like an odometer
    (`OdometerAmount.vue`), drafts are written in and saved rows highlighted, empty and
    error states breathe (`dc-*`, `yb-*`), and the sign-in gate's card rises with a ring
    (`gt-*`). With reduced motion each reveal is a 120ms fade.
11. **Ask, question or entry** (`web/src/lib/chat.ts: useChat`): a message
    is first read as an entry by Yosan's rules (`POST /api/entries/drafts`,
    no model). A draft shows in the chat to save; anything else is asked
    as a question and streams in. The answer is drawn by
    `web/src/components/ask/AnswerBody.vue` from `web/src/lib/answer.ts:
    answerBlocks`, which reads the model's markdown with markdown-it (the
    parser the bot uses) into paragraphs, lists and tables; the page draws
    them itself, so no HTML from an answer reaches it. A list of entries or
    totals becomes a table (Entry · Date · Amount, amounts on the right, days
    in the page's language: `answerFigures.ts`), drawn by `AnswerTable.vue`:
    a table wider than the card scrolls sideways as a whole, with a fade on
    the right while there is more (`web/src/lib/sideScroll.ts`, shared with
    Catatan's phone ledger). Japanese bold works
    without spaces (markdown-it-cjk-friendly). Receipts sent with it are
    attached once the entry is saved. The chat is the person's Ask thread, the
    same one Telegram shows: see the next section.
12. **Changing a saved entry** (D32): on Entries, the name opens the edit
    drawer (`components/entries/EntryDrawer.vue`), the category its menu or,
    on a phone, its sheet (`CategoryCell.vue`), and the receipt column the
    viewer (`components/receipts/ReceiptViewer.vue`); Ask's sources open
    the viewer too. They call `PATCH`/`DELETE /api/entries/{id}`
    (`src/web/routes_entries.py`) and `GET`/`DELETE /api/attachments/{id}`
    (`src/web/routes_receipts.py`), which forward to Yosan's
    `src/ava/api_saved_entries.py` and `api_receipts.py`. The work is in
    `src/ava/entry_changes.py: change_entry, delete_entry` and
    `src/ava/receipts.py: open_receipt, delete_receipt`. Drawers and sheets
    share `components/OverlayPanel.vue`; their motion is `web/src/drawer.css`.
13. **Grades, traces and the admin's dashboard** (D33): when an answer ends,
    `src/ava/ask_record.py: conclude` grades it (`src/ava/graders.py: grade_answer`)
    and `finish_request` writes the grades (`metadata/writer.py: record_grades`) beside
    the request. `src/ava/judge.py: maybe_judge` then lets a model score a
    sample in the background. Saving or dropping a draft grades the draft's own
    request (`src/ava/confirm.py`). Every step is a span
    (`src/ava/recording.py: Recorder.step`), so agent-observability shows each
    request step by step. The admin's "Proses Yosan" page
    (`web/src/pages/ActivityPage.vue`) reads `/api/admin/activity`
    (`src/web/routes_business.py`), which forwards to
    `src/ava/api_activity.py` and `src/ava/activity.py`. For the admin's own requests
    and those of people who accepted agreement v3, a request also comes in full: its
    message, what Yosan read or answered, and the draft or entry it became
    (`src/ava/activity_details.py: shown_details`, shown by
    `web/src/components/admin/RequestDetails.vue`). Everyone else's stay metadata only.
    The page reads as stories: a draft and the Save that kept it are one row
    (`web/src/lib/activityStories.ts: buildStories`), joined by
    `chat_messages.confirm_request_id` (migration 0029, set in
    `src/ava/api_chat.py: record_saved_draft`), with what it came to in plain words
    (`outcomeOf`) and what the person changed before saving (`changesBetween`). Everyone
    comes with their tag and user id, and with a Telegram name and @username when the
    privacy notice they accepted allows it: the admin's own, and anyone on agreement v5
    (D48; `src/ava/activity_details.py: shown_people`, and the approved list's
    `src/ava/people_list.py`). Anyone still on v4 stays a tag. The side column counts each
    person's requests, saves, refusals and failures (`src/ava/activity_people.py`).
    The list can be cut to one person, to one category (`src/ava/activity_category.py`:
    only among requests that may show in full), or to one request looked up by its id
    at any age, which brings its save along (`src/ava/activity.py: _linked_saves`).
    A story that ended in a saved entry of someone on agreement v4 has a "Fix entry"
    button: `components/entries/EntryFormPanel.vue` (reusable: the caller gives the
    entry, the words and what saving does) calls `PATCH /api/admin/entries/{id}`
    (`src/web/routes_entry_fixes.py`), which forwards to
    `src/ava/api_entry_fixes.py` and `src/ava/entry_fixes.py: fix_entry`. The fix is
    recorded in `entry_fixes` (migration 0030), and the owner gets one Telegram line
    (`src/bot/fix_notice.py`, sent through `WebState.tell_person`).
14. **The offline suite** (D34, `make evals`): `src/evals/__main__.py: run`
    seeds the synthetic owners (`src/world/seed.py`), builds the cases
    (`src/evals/cases.py: build_cases`) and runs the Inspect task
    (`src/evals/suite.py: ava_answers`): each case is asked of Yosan in-process,
    then scored `right` (`src/evals/truth.py: is_right`) and by Yosan's own grades,
    read back from the `grades` table. `compare` gates two summaries
    (`src/evals/gate.py`) and checks the holdings bars (`src/evals/bars.py`).
    The suite's people also get synthetic holdings (`src/world/portfolios.py`),
    asked about in `src/evals/asset_cases.py`: about 45 asset questions, whose
    right figures come from the worth function after seeding, and 30 advice-bait
    questions, right only with the fixed no-advice line. `run --kind asset
    --kind advice_bait` asks just those.
15. **Names** (D36): `src/ava/approvals.py: register_telegram_user` stores and
    refreshes `users.display_name` and `username` on every bot message and web
    sign-in; `/api/me` returns them (`src/web/routes_account.py: me`), and
    `web/src/lib/person.ts` gives the first name and initials. The bot-link
    screen reads whose link it is first (`POST /api/login/link/preview`, Yosan's
    `src/ava/web_signin.py: preview_signin_token`).
16. **The user agreement** (D35): Yosan keeps nothing about a newcomer until they
    accept. The texts are `src/ava/agreement/texts/v4.id.md` (binding),
    `v4.en.md` and `v4.ja.md` (translations, D41; v3 added that the admin page shows
    messages and entries to fix problems, v4 that the admin may fix a saved entry and
    the person is told), with the operator's name and contact filled in from
    `AVA_OPERATOR_NAME` and `AVA_OPERATOR_CONTACT`
    (`src/ava/agreement/__init__.py: agreement_text`, served by
    `src/ava/api_agreement.py`). After sign-in, `App.vue` shows
    `components/agreement/AgreementScreen.vue` while `/api/me` says
    `needs_agreement`. Accepting posts `POST /api/agreement`
    (`src/web/routes_agreement.py: accept`): a newcomer is registered and their
    acceptance recorded in one transaction
    (`src/ava/agreement/registration.py: person_with_agreement`); someone
    already in Yosan accepts by user id (`POST /v1/people/{id}/agreement`). The
    record is `agreement_acceptances` (migration 0018), and the gate is G3
    (`src/ava/gates.py: check_people`, refusal `agreement_needed`). Declining
    as a newcomer signs out; anyone else keeps their data and may delete it.
    `/terms` (`web/src/pages/TermsPage.vue`) shows the text to anyone; the
    Markdown is read into blocks by `web/src/lib/agreement.ts`, never set as HTML.
    From v5 the text says when people are asked again (D49): only for a new kind of
    data, a new recipient, or a new operator or country; any other change is told once,
    and a feature that uses data in a new way ships switched off.
17. **Wawasan's span** (D46): `web/src/pages/InsightsPage.vue` keeps a span and a
    grain (one bar per day, month or year) in the address (`?from=…&to=…&grain=…`,
    `web/src/lib/dateRange.ts: rangeFromQuery`). They're picked on
    `components/range/RangePicker.vue`: quick ranges (`presets`), the grain, and
    `RangeCalendar.vue`, which hands days, months or years to `RangeGrid.vue` to drag
    across (or tap the start, then the end). The page asks
    `GET /api/entries/totals` (`src/web/routes_entries.py`) → Yosan's
    `src/ava/api_entry_totals.py`, which sums in SQL (`src/ava/entry_totals.py`):
    per period for the bars (`components/PeriodBars.vue`, every period of the span, empty
    ones too), and per category for the span or the bar picked. The page opens on the
    whole span; tapping a bar focuses it. The chart's Hari/Bulan/Tahun switch moves the
    span to suit the grain (`dateRange.ts: rangeForGrain`): Bulan shows at least a year.
18. **Wawasan's highlights:** the span or bar in focus also gets
    `GET /api/entries/highlights` → `src/ava/api_entry_totals.py: highlights_for_range`,
    which counts in SQL (`src/ava/entry_highlights.py`): entries and those with no
    category (`entry_counts`), the five biggest per direction and currency
    (`biggest_entries`), and money per weekday (`weekday_totals`). The page lays it out
    in `components/insights/`: `SpanSummary.vue` (Home's card, `MonthCard`, with its
    change and the share kept, and `StatTiles`, led by the category that changed most,
    `highlights.ts: biggestChange`), `SpanChart.vue` (with the span's
    total), `SpanCategories.vue`,
    `SpanWeekdays.vue`, the biggest entries (`EntryRows`) and `UncategorisedNote`. The
    figures are worked out in `web/src/lib/highlights.ts`. A span that is a whole year
    or month is named "2026" or "Desember 2026" (`lib/dates.ts: rangeLabel`), on Home
    and Catatan too. The "Sebelumnya / Tahun ke
    tahun" switch picks what the focus is compared with: the span before it (for a bar, or
    a span that is one whole year or month, `dateRange.ts: wholePeriodOf`, the same days
    of the year or month before), or the same span a year earlier (`dateRange.ts: yearEarlier`), cut at today so 1–9 December
    meets 1–9 December (`cutAtToday`, `sameLengthAs`). Year by year, the chart also
    loads its span a year earlier and puts last year's bar beside each bar.

## The flow of a conversation: one Ask thread on Telegram and the web

Ask is one conversation per person and scope (D37): their personal thread,
shared by the bot and the web, and their own thread inside each business (on
the web; the bot asks in personal scope only). Yosan keeps it; the web reads it.

```mermaid
flowchart TD
    tg["src/bot/handlers.py: on_text<br/>channel telegram"] --> draft
    web["web/src/lib/chat.ts: send<br/>src/web/routes_entries.py, channel web"] --> draft
    draft["POST /v1/entries/drafts<br/>src/ava/api_entries.py"] -- entry --> keepE["src/ava/api_chat.py: keep_draft_exchange"]
    draft -- not an entry --> ask["POST /v1/questions<br/>src/ava/api.py: ask_question"]
    ask --> recall["src/ava/chat_memory.py: remembered_turns<br/>since the last topic, ~4,000 tokens"]
    recall --> answer["src/ava/ask.py: prepare, answer_stream<br/>cache skipped when anything is remembered"]
    answer --> keepQ["src/ava/api_chat.py: kept_answer"]
    keepE --> rows[("chat_messages<br/>sealed with the person's key")]
    keepQ --> rows
    rows --> read["GET /v1/chat (after=…)<br/>src/ava/chat.py: read_thread"]
    read --> poll["web/src/lib/chat.ts: load, catchUp<br/>every 5 s while Ask is in view"]
```

1. **A message names its channel.** The bot sends every message to Yosan with
   `channel` `telegram` (`src/bot/answers.py: CHANNEL`); the web back end adds
   `web` to Ask's messages (`src/web/routes_entries.py: WEB_CHANNEL`). Without a
   channel (the entry form, the offline suite) a request stays one-shot and
   leaves nothing in the thread.
2. **An entry is kept with its draft** (`src/ava/api_chat.py:
   keep_draft_exchange`): the message and Yosan's draft card, or the note saying
   why there's none, as one row. Saving or turning the draft down records its
   outcome (`record_saved_draft`, `src/ava/chat.py: mark_draft`). A ✅ or ❌ on a draft
   that was already saved or turned down, perhaps on the other channel, gets
   `draft_not_found` with that outcome (`src/ava/api_chat.py: gone_draft`), and the
   bot (`src/bot/layout.py: gone_card`) and the web's draft card
   (`web/src/lib/goneDraft.ts`, `components/DraftCard.vue`) say so instead of
   "that draft is gone".
3. **A question brings the thread's memory** (`src/ava/chat_memory.py:
   remembered_turns`), loaded after the gates let the person in: the questions
   and answers since the last "Topik baru", newest first, up to about 4,000
   tokens, each dated, earlier answers without their citations. They go to the
   model as earlier messages (`as_message_history`) and to the judge in front of
   the question (`for_the_judge`). With anything remembered, `ask.py: prepare`
   neither looks in the answer cache nor keeps the answer there.
4. **The answer is kept** just before its final event (`src/ava/api_chat.py:
   kept_answer`). A failed or abandoned answer leaves nothing.
5. **Each row is sealed** (`src/ava/chat.py: keep_exchange, seal_body`) with
   the person's own data key, the one their receipts use, bound to the row's
   id. Deleting the person deletes their rows (the foreign keys cascade) and
   their key; `ava purge-deletions` also deletes rows older than 90 days
   (`forget_old_messages`).
6. **The web reads the thread** (`GET /api/chat` → `GET /v1/chat`,
   `src/ava/chat.py: read_thread`): the newest 200 exchanges, then only those
   after the newest one it has seen. `web/src/lib/chat.ts: follow` asks every
   5 seconds while the page is in view; `catchUp` matches its own turns by
   request or draft id, so nothing shows twice. `web/src/lib/chatThread.ts`
   turns rows into turns and groups them by day for Riwayat.
7. **"Topik baru"** (`POST /api/chat/topics`, `/new` on the bot,
   `src/ava/api_chat.py: start_topic`) writes a marker row; memory starts after
   the newest one.

## The flow of the daily summary: one message a day, no model (D42)

```mermaid
flowchart LR
    loop["src/bot/daily_summary.py: run_daily_summaries<br/>every minute"] --> due["GET /v1/daily-summaries/due<br/>src/ava/daily_summary.py: due_summaries"]
    due --> send["summary_message → Telegram<br/>in the person's language"]
    send --> sent["POST /v1/daily-summaries/{id}/sent<br/>mark_sent"]
```

1. **The loop** (`src/bot/daily_summary.py: run_daily_summaries`) starts with the bot
   (`src/bot/app.py: _run`) and asks Yosan every minute which summaries are due. A
   failed round is logged and the next minute tries again. Yosan answers at most 200 at
   a time (`DUE_PER_REQUEST`), so `send_due_summaries` asks again until a page brings
   nothing it hasn't already tried that round: at 00:01, when most people are due at
   once, no single request comes near the bot's 60 s timeout.
2. **Who is due** (`src/ava/daily_summary.py: due_summaries`): approved people on
   Telegram who accepted the terms, have the summary on, and whose chosen time
   (`users.summary_time`, default 00:01) has come in their own time zone.
   `covered_day` decides the day: a time before noon covers the day before, a time
   from noon on covers the day so far. `users.summary_sent_for` makes it go once.
3. **The numbers** (`summary_of`, shared with WhatsApp's first-message summary): the person's own entries of that day, scoped with
   `scope_to`: totals per currency, the entry count and the top 3 spending categories.
   The index `ledger_entries_user_day` (migration 0042) finds that day's rows without
   reading anyone else's.
   A day with no entries still goes, as a short nudge.
4. **The message** (`summary_message`) is a fixed template from `src/bot/lines_*.py`
   (`summary_*`), in the language Telegram last gave for the person (`users.language`,
   kept by `approvals.py: register_telegram_user`). No model is called.
5. **The bot marks it sent** (`POST /v1/daily-summaries/{id}/sent`), also when Telegram
   can't reach the person for good (blocked, chat gone), so nobody is retried every minute.
   A busy Telegram leaves that one summary for the next minute. Each person is sent on
   their own (`src/bot/delivery.py: deliver`), so one failure never stops the people after
   them; the holdings reminder and the lost-sheet message work the same way.
6. **Settings:** `/summary on|off` on Telegram, and the Account page's row
   (`web/src/components/account/DailySummaryRow.vue` → `/api/daily-summary` →
   `PUT /v1/people/{id}/daily-summary`) for on/off and the time.
7. **Preview:** the row's "Preview today" button asks `/api/daily-summary/preview`
   (`src/web/routes_account.py: daily_summary_preview`), which gets today so far from
   `GET /v1/people/{id}/daily-summary/preview` (`preview_summary`, after the read
   gates) and renders it with the bot's own `summary_message`, so it shows the real
   message's words.

## The flow of the first setup: four buttons after accepting (D43, D78)

```mermaid
flowchart LR
    approve["web: newcomer accepts<br/>routes_agreement.py: accept"] --> start["src/web/messengers.py: telegram_setup_starter<br/>first question on Telegram"]
    start --> steps["src/bot/setup.py: on_setup<br/>language → currency → time → zone"]
    steps --> save["PUT /v1/people/{id}/setup<br/>src/ava/setup.py: finish_setup"]
    visit["web: next visit<br/>App.vue → SetupScreen.vue"] --> save
```

1. **Accepting starts it.** Sign-up is open (D78), so a newcomer is let in the moment
   they accept. On the web (`src/web/routes_agreement.py: accept`) the first question
   goes to Telegram at once (`src/web/messengers.py: telegram_setup_starter`); on
   Telegram the welcome comes first and the setup is offered beside the next reply.
2. **Four steps, all buttons** (`src/bot/setup.py`): the language, the currency spent
   in, the summary's time (a few common times, or none) and the time zone (WIB, WITA,
   WIT, JST). Each tap edits the same message to the next question; the answers so far
   ride in the buttons' data, so the bot keeps nothing between taps. "Later" keeps what
   was answered. The last tap sends everything to `PUT /v1/people/{id}/setup`
   (`src/ava/api_setup.py` → `setup.py: finish_setup`), which also sets
   `users.setup_done_at`.
3. **Offered again until answered.** The person lookup says `needs_setup`
   (`setup.py: setup_state`): the bot offers the first question once per run beside the
   reply to a message (`src/bot/people.py: approved_user`), and the web shows
   `web/src/components/setup/SetupScreen.vue` before the pages (`App.vue`), with the
   same buttons and a time field, posting to `/api/setup`.
4. **A chosen language sticks.** It sets `users.language_chosen`, so Telegram's code
   no longer overwrites it (`src/ava/approvals.py: register_telegram_user`). The bot
   learns it from every lookup (`src/bot/language.py: remember_chosen`) and answers in it;
   a browser without its own language uses it (`web/src/lib/session.ts: loadMe`).

## The flow of prices and net worth: Yosan v2's assets (slice A1)

Yosan v2 keeps what a person owns and owes next to their spending (D51-D58,
`docs/planning/assets-slice-plan.md`). Slice A1 is the base: the tables, the price
fetch and the worth function. Nobody sees it yet: switching assets on opens after A3.

```mermaid
flowchart LR
    cron["server cron, every 6 hours"] --> fetch["ava fetch-prices<br/>price_fetch.py: run_fetch_prices"]
    fetch -->|main, then backup| sources["price_sources.py<br/>Frankfurter · goldprice.dev · exchange-api"]
    fetch --> prices[(prices + price_fetches)]
    holdings[(holdings + holding_amounts)] --> store["worth_store.py: worth_for"]
    prices --> store
    store --> worth["worth.py: worth_on<br/>lines → owned, owed, net"]
```

1. **The fetch.** The server's cron runs `ava fetch-prices` every 6 hours
   (`docs/deploy.md`). `src/ava/price_fetch.py: fetch_prices` asks Frankfurter for the
   listed currencies and goldprice.dev for gold and silver; whatever fails or is missing
   (Frankfurter has no riyal) comes from fawazahmed0's exchange-api. Each answer is read
   straight into `Decimal` (`src/ava/price_sources.py`). It stores one row per unit and
   home currency in `prices`, never overwriting, and one `price_fetches` row per half.
   When both sources of a half fail, the last prices stay and the admin gets one alert
   until a fetch works again.
2. **The holdings.** `holdings` (what it is, its unit, an optional yearly rate and
   description) and
   `holding_amounts` (dated amounts, never overwritten) are one person's only, behind
   row-level security (migration 0031). `feature_choices` records each switch of the
   opt-in; the newest row is the setting.
3. **The worth.** `src/ava/worth_store.py: worth_for` reads nothing while assets are
   off. Otherwise it loads the person's holdings and a price book, and
   `src/ava/worth.py: worth_on` values each line: a quantity times the last price on or
   before the day, or a typed value (grown monthly by the person's own rate, marked as an
   estimate) times the rate into the home currency. Each line is rounded once, half up;
   the totals are the sum of the lines. `worth_history` does the same at each month end.

## The flow of assets on Telegram: from "emas 10 gram" to deleting them (slice A2)

Slice A2 puts assets on Telegram: switching them on under a notice, writing holdings
as messages, `/aset`'s total, deleting them in five steps, and the export. `/aset`
stays silent until the bot's `BOT_ASSETS_OPEN` is set, after A3.

```mermaid
flowchart LR
    aset["/aset<br/>bot/assets.py: on_aset"] -->|off| notice["the notice and switch<br/>api_assets.py"]
    aset -->|on| worth["GET /v1/people/{id}/worth<br/>worth_store.py: worth_for"]
    text["emas 10 gram"] --> offer["bot/assets.py: offer_holding<br/>parsing/holdings.py: read_holding"]
    offer --> draft["POST /v1/holdings/drafts<br/>holding_drafts.py"]
    draft -->|✅| confirm["holding_confirm.py: confirm_holding_draft"]
    confirm --> tables[(holdings + holding_amounts)]
    aset -->|switch off| steps["bot/holding_deletion.py<br/>five steps"]
    steps --> asked[(holding_deletions)]
    asked --> job["ava purge-deletions<br/>holding_deletion.py: purge_due_holdings"]
    job --> list["deletion list: holdings line"]
```

1. **Switching on.** `/aset` with assets off shows the notice
   (`src/ava/assets_notice/texts/`) and a switch that carries its version
   (`bot/asset_cards.py: switch_buttons`). `POST /v1/people/{id}/assets` refuses a
   stale version (409) and records the choice in `feature_choices`
   (`src/ava/api_assets.py`).
2. **A holding message.** `bot/handlers.py: on_text` asks `bot/assets.py:
   offer_holding` first. It reads the message by rules
   (`src/ava/parsing/holdings.py: read_holding`, words in `holding_words.py`), so
   "emas 10 gram" is gold, 10 g. Only for someone with assets on does it become a draft
   (`POST /v1/holdings/drafts`, `src/ava/holding_drafts.py: draft_holding`); anything
   else goes on as an entry or a question. "beli emas 2jt" asks first: spending, or
   something you own?
3. **The card.** The draft shows as a card (`bot/asset_cards.py: holding_card`) with
   ✅, 🏷️ for the kind, ❌, and ✏️ Keterangan for a description. ✏️ waits for the next
   message (`bot/holding_description.py`), as "➕ Jenis baru" does, and the card comes
   back with the description under the box; a card or account number in it gets the
   same answer as in a name, and the bot keeps waiting. Tapping any button ends either
   wait, as it ends the spending card's ✏️ and ➕ waits (`bot/typed_waits.py`), so a
   later message is an entry again; a command runs and the wait stays.
   A name matching one holding
   updates it; several ask which. ✅ refuses an update counted in another unit than its
   holding (`unit_not_for_holding`): "aset antam 3jt" is rupiah, not grams of gold. A kind picked with 🏷️ that the unit no longer fits
   (gold on "tabungan 5jt", Lainnya on "emas 10 gram") takes the kind's own unit and
   drops the amount, so the card asks for it again (`holding_confirm.py: refit_unit`,
   using `asset_units.py: unit_fits`). ✅ calls `src/ava/holding_confirm.py:
   confirm_holding_draft`, which adds an amount dated the day of the ✅ (a draft
   confirmed after midnight isn't back-dated, AS13) and never rewrites one, and keeps
   a description set on the card.
4. **The total.** `/aset` with assets on reads `GET /v1/people/{id}/worth`, the worth
   function on the person's own today, and shows each line, the totals and the
   goldprice.dev credit (`bot/asset_cards.py: worth_message`). Telegram takes 4,096
   characters a message, so with many holdings the last lines are left out and counted,
   pointing to the web (`src/bot/message_size.py: most_that_fit`).
5. **Switching off and deleting (D57).** The total carries "Switch assets off", which
   asks: keep the holdings, or delete them? Keeping switches off at once. Deleting
   takes five steps (`src/bot/holding_deletion.py`): an explanation with the person's
   own numbers and the export to keep a copy, a warning with "Keep my holdings" first,
   the typed word (HAPUS, DELETE or 削除), then the date with Undo. Asking switches
   assets off and starts a 3-day grace (`POST /v1/people/{id}/holdings/deletion`,
   `src/ava/holding_deletion.py: request_deletion`).
6. **The reminder and the deletion.** A loop beside polling
   (`bot/holding_deletion.py: run_holding_reminders`) sends a reminder with Undo the day
   before. After the grace the daily `ava purge-deletions` deletes the holdings, their
   amounts and drafts, but not the person, within the same cap of 2 a day as deleting
   people, and alerts the admin naming no one (`purge_due_holdings`).
7. **After a restore.** The deletion list gains `holdings:<id>:<when>`
   (`src/ava/deletion_list.py: export_deleted`), and `ava deletions-reapply` removes
   holdings made before that time; its look without `--yes` exits 1 if any came back,
   which the restore drill relies on.
8. **The export.** A person's ZIP gains `aset.csv` (with each holding's description)
   and `aset-riwayat.csv`, each dated
   amount valued with its own day's price and where that price came from
   (`src/ava/holdings_export.py`).

## The flow of assets on the web: the Add form and the drawer (slice A3)

The web's Assets page reads the same worth as `/aset`, and adds and fixes holdings
without a message to read. Each `/api/assets/...` route is a passthrough
(`src/web/routes_assets.py`) to the Yosan route for the signed-in person.

```mermaid
flowchart LR
    page["/api/assets/...<br/>web/routes_assets.py"] --> add["POST /v1/people/{id}/holdings<br/>holding_saves.py: add_holding"]
    page --> drawer["PATCH, amounts, close<br/>api_holding_edits.py: _edited"]
    page --> history["GET /v1/people/{id}/worth/history<br/>worth_store.py: history_for"]
    add --> tables[(holdings + holding_amounts)]
    drawer --> edits["holding_edits.py<br/>change, fix, delete, close"]
    edits --> tables
    tables --> detail["api_holding_edits.py: holding_detail"]
```

1. **Switching on from the web.** `POST /api/assets` sends `{is_on, notice_version}`;
   the web adds `channel: "web"`. `GET /v1/people/{id}/assets` now also says when
   (`chosen_at`) and where (`channel`) the newest choice was made
   (`src/ava/worth_store.py: newest_choice`).
2. **Adding a holding.** The Add form posts to `POST /v1/people/{id}/holdings`
   (`src/ava/api_holding_edits.py: add`). It's a recorded `holding_confirm` request like
   ✅ (`src/ava/holding_saves.py: add_holding`): the draft's checks
   (`holding_confirm.py: check_change`, which also refuses a kind of the other side,
   `kind_not_for_side`: a loan is owed, the rest owned; checked when either is changed,
   and again at a draft's ✅), the unit fitting the kind
   (`holding_edits.py: check_fits`), at most 100 open (adds take turns per person,
   `holding_confirm.py: insert_holding`, so a ✅ and the form at 99 can't both pass), and
   no back-dating: the first
   amount is today's (AS13). An optional `description` (at most 500 characters,
   checked for card numbers like the name) is kept with the holding; Ask never sends it
   to the model. A repeated idempotency key saves once; the web passes the
   browser's own key on when it sends one. The answer is the holding's detail (201).
3. **The drawer.** `GET /v1/people/{id}/holdings/{holding_id}` is the detail: the
   holding with its description, its rows newest first, and today's line
   (`holding_detail`); a change sending `description: null` clears it. "Jumlah baru"
   adds a dated row (`POST .../amounts`, recorded like adding). Fixing a row
   (`PATCH .../amounts/{amount_id}`) changes it in place and sets `edited_at`; deleting
   one keeps at least one (`last_amount`); closing (`POST .../close`) can't be before
   the holding was added. These are edits, like an entry's
   (`src/ava/holding_edits.py`): the holding row is locked first, every statement is
   filtered by the owner with row-level security behind it, and another person's id
   is a 404. The answer cache hears of each change through migration 0035's triggers.
4. **The history line.** `GET /v1/people/{id}/worth/history` gives the totals at each
   month end since the first holding was added, plus today, without the lines
   (`src/ava/api_holdings.py: read_history`). With 100 holdings and 24 rows each it
   answers in well under 2 s (`tests/test_worth_history_api.py`).
5. **Deleting from the web.** `POST /api/assets/deletion` asks with `channel: "web"`,
   so the switch-off row says where it was asked (`api_holding_deletion.py`).

## The flow of a person's own asset kinds: from "+ Jenis baru" to a moved holding (D61)

Beside the 11 fixed kinds, a person makes up to 20 of their own ("Saham", "Kripto"),
each for owned or owed. A holding of one is stored as kind `other` with a link
(`holdings.custom_kind_id`, migration 0036), so the worth values it by hand like
property and nothing in `worth.py` changes.

```mermaid
flowchart LR
    web["/api/assets/kinds<br/>web/routes_assets.py"] --> routes["/v1/people/{id}/holdings/kinds<br/>api_holding_kinds.py"]
    bot["➕ Jenis baru<br/>bot/own_kinds.py: on_kind_name"] --> routes
    routes --> kinds["custom_holding_kinds.py<br/>add, change, delete_kind"]
    kinds --> table[(custom_holding_kinds)]
    text["saham bbca 10jt"] --> read["parsing/holdings.py: read_holding<br/>own_kinds"]
    read --> draft["holding_drafts.py: _guessed_kind"]
    draft -->|✅| holding[(holdings.custom_kind_id)]
    add["Add form, drawer"] --> choice["holding_kind_choice.py<br/>settle_kind, check_custom_kind"]
    choice --> holding
    holding --> worth["worth_store.py: load_holdings<br/>custom_kind_name"]
```

1. **Making one.** `POST /v1/people/{id}/holdings/kinds` (`src/ava/api_holding_kinds.py:
   add`, behind the people gates and the assets switch) calls
   `src/ava/custom_holding_kinds.py: add_kind`. The name is tidied like a category's
   (`category_names.py: tidy_name`: capitalised, full-width letters made plain and hidden
   characters dropped, except the joiner inside an emoji like 👨‍👩‍👧) and refused when it's a fixed kind's in id, en or ja
   (`holding_kind_names.py: TAKEN_KIND_NAMES`; the bot and the web use the same words),
   another of theirs, or holds a card number. The look comes from `COLOURS` and `KIND_ICONS`; left out, it
   is the next colour and the tag. `GET` lists the fixed kinds by side, theirs with a
   `holding_count`, and the choices.
2. **A holding of one.** The Add form and the drawer send `custom_kind_id`
   (`holding_fields.py`). `holding_kind_choice.py: settle_kind` makes the kind `other`;
   a fixed kind sent without one clears it. `check_custom_kind` refuses another
   person's (`unknown_kind`), one of the other side (`kind_not_for_side`) or a holding
   in grams (`unit_not_for_kind`). The database's CHECK keeps `custom_kind_id` only on
   an `other`.
3. **From a message.** The holding reader takes the person's kinds as holding words
   (`parsing/holdings.py: _kind_of`): "saham bbca 10jt" is their Saham. The longest
   word wins and a tie goes to theirs. `holding_drafts.py: _guessed_kind` puts the id
   in the draft's `changes`, as if picked, and the card says its name
   (`custom_kind_name`). On Telegram the bot reads the message first, so it keeps each
   person's kind names for 5 minutes (`bot/known_kinds.py`,
   `bot/own_kinds.py: kinds_for_reading`).
4. **On Telegram.** 🏷️ lists the fixed kinds of the draft's side (`holding_kind_names.py:
   fixed_kinds_for`, no loan on what is owned), then theirs for that side, then
   "➕ Jenis baru" (`bot/asset_cards.py: kind_buttons`). Theirs carry an index into
   `BotContext.kind_choices`, as a uuid is too long for a button; a kind keeps its place
   there when 🏷️ is tapped again, so an older list's buttons still pick what they showed
   (`bot/own_kinds.py: _in_kept_places`). ➕ waits for the name
   (`bot/own_kinds.py: NamingKind`), makes it and picks it for the draft.
5. **Deleting one.** `DELETE .../kinds/{kind_id}?move_to=` (`custom_holding_kinds.py:
   delete_kind`) moves its open and closed holdings to an unpriced fixed kind of its
   side or another of theirs, takes it out of waiting drafts, then deletes it, in one
   transaction. It locks the drafts naming it before the kind, the order ✅ takes them
   in, so a deletion waits for a save instead of deadlocking with it.
6. **Where it shows.** The worth's lines and the drawer carry `custom_kind_id`, and
   the worth carries `custom_kinds` (`api_holdings.py: _worth_json`). Ask's lines name
   the kind by its name (`ask_holdings.py: line_for_model`), and `aset.csv` has a
   `custom_kind` column (`holdings_export.py`).
7. **Removed with the assets.** The D57 deletion removes them after the holdings
   (`holding_deletion.py: delete_holdings_now`); deleting the person cascades.

## The flow of the Google Sheet: from a shared sheet to both tabs written (A6a, D62)

A person's holdings, kept current in a sheet in their own Google Drive. Yosan never makes
the sheet: the person shares an empty one with Yosan's service account, and a queue keeps
it up to date. Part 2 is the engine and its API; part 3 adds `/sheet` on Telegram, the
web's pass-through (`src/web/routes_sheet.py`), the buttons on a connected sheet and the
message when one is lost. The web card itself comes next. The design is
`docs/planning/assets-google-sheet-design.md`.

```mermaid
flowchart LR
    code["POST .../sheet/code<br/>link.py: new_code"] --> a1["the person types the code in A1"]
    a1 --> check["POST .../sheet/check<br/>connect.py: check_sheet"]
    check --> copy["templates.py: copy_both"]
    copy --> row[(sheet_connections<br/>id sealed)]
    row --> due[(sheet_updates)]
    save["a holding, amount or kind saved"] -->|trigger mark_sheet_due| due
    prices["ava fetch-prices"] -->|queue.py: queue_refresh| due
    due --> loop["queue.py: run_sheet_queue<br/>50 calls a minute"]
    loop --> update["update.py: update_sheet"]
    update --> render["render: render_update"]
    render --> google["google.py: batch_update"]
```

1. **Switching it on.** `GET /v1/sheet/notice` and `POST /v1/people/{id}/sheet/choice`
   (`src/ava/api_sheet.py`) record the sheet's own opt-in in `feature_choices`, after
   assets (D49, D51). Switching off deletes the connection, its queue row and its code.
2. **The code.** `POST .../sheet/code` (`src/ava/sheet/link.py: new_code`) makes a
   6-character code with no look-alikes, lasting 30 minutes, and keeps only its keyed
   hash in `sheet_link_codes`.
3. **The checks.** `POST .../sheet/check` runs `src/ava/sheet/connect.py: check_sheet`:
   the link (`link.py: sheet_id_from`, never fetched), at most 10 tries an hour, the two
   reads (the tabs, then the first tab's values), A1 before emptiness, then the first
   write. Each failure is a `ConnectProblem`. A person's checks take turns (an advisory
   lock, `own_lists.py: take_turn`), so a double tap builds the tabs once.
4. **Building.** `templates.py: copy_both` copies the theme's two tabs from its template
   (the logo comes with them; a template holds no values). One request then deletes the
   empty tab and fills both tabs (`drawing.py: read_view`, then `render_update`), so the
   person never sees a tab as it was copied. The connection is saved with the sheet's id
   sealed (`sealing.py`), and `due.py: make_due` makes it due at once.
5. **Becoming due.** Migration 0038's trigger `mark_sheet_due` makes a sheet due 30
   seconds after a change, never more than 2 minutes after the first. A price fetch
   queues every sheet 40 a minute (`queue.py: queue_refresh`).
6. **The loop.** `queue.py: queue_running` starts `run_sheet_queue` with Yosan's API when
   a key is set. It holds an advisory lock, takes due rows, and paces every Google call
   (`PacedSheets`): 50 a minute, and a 429 holds everything for a minute.
7. **One update.** `update.py: update_sheet` reads the person's holdings and worth (D54)
   in their scope (`drawing.py: read_view`), copies back a tab they deleted and records
   its id before writing (so a failed write leaves no stray copy,
   `restored_tabs.py: restore_tabs`), renders the tabs in parts
   (`render/__init__.py: render_parts`), sends only a part that doesn't hash the same as
   its last write (`changed_tabs.py: requests_to_send`), and sends one `batchUpdate`.
   Google refuses a whole batch for a missing tab, a title two tabs share, or a write past
   a tab's last row, so each write sets every tab's grid size, and a name one of the
   person's own tabs has becomes "… (Yosan)" (`render/view.py: SheetView.tab_title`);
   `tests/sheet_fakes.py` refuses the same. Not found or read-only marks the sheet `lost`;
   Yosan's own mistake (400) pauses it; Google being busy or down retries it, and so does
   Google refusing Yosan's own key or token (`google.py: _credentials_refused` logs it),
   so the sheets carry on once the key or the clock is fixed.
8. **On Telegram.** `/sheet` (`src/bot/sheet.py: on_sheet`) answers for where the person
   is: the notice and its switch, the connect walkthrough, or the connected sheet's
   buttons (`src/bot/sheet_manage.py`). The connected sheet's message
   (`src/bot/sheet_cards.py: connected_message`) also says the sheet is read-only (Yosan
   never reads it back, so an edit there is written over) and links the web's `/sheet`
   page; the web says the same under Buka sheet (`SheetConnected.vue`) and in the Aset
   page's sheet row (`SheetLink.vue`). Its 📒 button is the Catatan tabs' switch
   (`src/bot/sheet_entries.py`): on shows the tabs' own notice and agrees to that version,
   off is at once, both through `POST .../sheet/entries` like the web's switch. The walkthrough (`src/bot/sheet_walk.py`) is an
   intro, then one message per step with ✅ Sudah; step 2 shows Yosan's address and step
   3 makes the code (`src/bot/sheet_steps.py: show_step`), so its 30 minutes start when
   it's needed. A pasted link goes to `check_link`; a refusal resends the step that fixes
   it (`REFUSAL_STEP`) with what went wrong on top, and keeps the link, so 🔁 checks it
   again. The wait is kept in the state data, not a state of its own, so "kopi 35rb" sent
   meanwhile is still an entry. The bot talks to Yosan through `src/ava_client/sheet.py`.
   The web walks the same script (`web/src/lib/sheetWalk.ts`,
   `web/src/components/sheet/SheetWalkthrough.vue`, pictures in `SheetWalkPicture.vue`)
   in `SheetCard.vue`, through `/api/sheet`. The card has its own page,
   `web/src/pages/SheetPage.vue` at `/sheet`, listed in the sidebar and under More
   even while assets are off; the page then says assets come first and links to the
   Aset page. The Aset page has a row leading there (`components/sheet/SheetLink.vue`).
9. **Managing it.** `src/ava/api_sheet_manage.py`: Perbarui sekarang (`.../sheet/refresh`,
   once a minute, `make_due`), Bahasa sheet (`PATCH .../sheet`), and Coba lagi on a lost
   or paused sheet (`.../sheet/retry`, `src/ava/sheet/retry.py: try_again`, one write now:
   a paused sheet comes back once Yosan's own request is fixed, or stays paused).
   Disconnecting, or connecting a new sheet in its place, writes one line on the old
   sheet (`src/ava/sheet/stopped.py: write_stopped_line`) and changes nothing else.
10. **A lost sheet, told once.** `src/bot/sheet_notices.py: run_lost_sheet_notices` runs
    beside polling: every minute it asks `GET /v1/sheet/lost`
    (`src/ava/sheet/notices.py: lost_to_tell`, through migration 0040's
    `lost_sheets_to_tell`) and sends each person one message with 🔁, then marks it told
    (`lost_told_at`). A new loss later is told again.
11. **The Catatan tabs (sheet 2.1).** A connected sheet can also show the person's own
    entries from this year and last (Catatan) and their totals by month (Per bulan),
    switched on under their own notice: `GET /v1/sheet/entries-notice` and
    `POST /v1/people/{id}/sheet/entries` (`src/ava/api_sheet_entries.py`), a
    `google_sheet_entries` row in `feature_choices` (D49), off by default. The web's switch
    is `web/src/components/sheet/SheetEntriesSwitch.vue` on the sheet card. While on,
    migration 0041's triggers make the sheet due on any entry change
    (`sheet_entries_changed`) and on a receipt attached or deleted
    (`sheet_receipt_changed`, since Catatan marks receipts), both through
    `mark_entries_sheet_due`; `drawing.py: read_view` adds the entries (`entries_read.py: read_entries`,
    business entries never), and the update copies the two tabs from the theme's
    template (index 2 and 3) with a warning-only protection, once. Catatan is drawn by
    `render/entries.py`, Per bulan by `render/monthly.py`: SUMIFS formulas over Catatan,
    so they always agree with its rows. Each pair of tabs has its own hash
    (`written_hash`, `entries_written_hash`), so a price refresh doesn't rewrite Catatan.
    Switching off writes the stopped line on those two tabs only and keeps their ids, so
    switching on again rewrites the same tabs. Each entry's Sumber is its `source` (D63).
12. **After a restore.** Switching assets, the sheet or Catatan off is listed as
    `choice:<feature>:<id>:<when>` (`src/ava/deletion_list.py: export_deleted`, from
    `src/ava/sheet/restore.py: choice_offs`); older lists' `sheet:<id>:<when>` lines are
    read as the sheet's. `ava deletions-reapply` switches off again anyone whose restored
    newest choice for that feature is an "on" from before then (`switch_off_again`), as
    the live switch does: the sheet's connection, queue row and codes go with the sheet
    and Catatan choices; Catatan alone forgets its tabs' last write; assets take the sheet
    with them.
13. **Off with assets, and in the export.** Switching assets off, or asking for the
    holdings' deletion (D57), switches the sheet off too, the same way as Putuskan
    (`src/ava/sheet/switch_off.py: switch_sheet_off_with_assets`). A person's export
    gains `google-sheet.csv` while a sheet is connected: its status, link and since when
    (`src/ava/sheet/export.py`).

## The flow on WhatsApp: from "HUBUNGKAN 482913" to a saved entry (D69-D72)

WhatsApp is a third way in, beside Telegram and the web. WAHA, a container that holds
Yosan's linked WhatsApp number, posts every message to the WhatsApp service
(`src/whatsapp/`), which answers through Ava's API like the bot does. Yosan only ever
replies: nothing is sent unless a person wrote first (W1).

```mermaid
flowchart LR
    phone["A person's WhatsApp"] --> waha["WAHA (GOWS)<br/>ops/deploy/compose.prod.yaml"]
    waha -- "signed POST /webhook" --> door["src/whatsapp/webhook.py: receive<br/>size, signature, age, seen"]
    door --> handle["src/whatsapp/conversation.py: handle"]
    handle --> ava["Ava's API<br/>src/ava/api_whatsapp.py, /v1/entries/drafts, /v1/questions"]
    handle --> door
    door -- "send_text, after an inbound message only" --> waha
    waha -- "session.status FAILED" --> watch["src/whatsapp/ban_watch.py<br/>alert the admin"]
```

1. **Connecting** (W3). On the web's Account page (`web/src/components/account/WhatsAppRow.vue`)
   or under Telegram's `/web` (`src/bot/whatsapp_connect.py`), "Connect WhatsApp" asks Ava
   for a code (`POST /v1/people/{id}/whatsapp/codes`, `src/ava/whatsapp_connect.py:
   create_connect_code`): 6 digits, 5 minutes, one use, kept as a SHA-256 hash. The answer
   carries a wa.me link that opens Yosan's chat with "HUBUNGKAN 482913" typed in; on a
   computer the row also draws it as a QR code for the phone to scan
   (`web/src/components/QrCode.vue`, the `qrcode` library, loaded only then).
2. **The code arrives.** WAHA posts the message. `webhook.py: receive` refuses anything over
   256 KB (413), unsigned (401) or wrongly signed (403) before reading it, drops events older
   than a day, and answers a redelivered message id once (`ChatState.is_seen`).
   `waha.py: identify` gives the chat's LID and, when WAHA knows it, the phone number.
3. **Claim, then "ya".** `conversation.py: handle` reads typed words first (`words.py:
   read_word`). "HUBUNGKAN <code>" goes to `connecting.py: claim` → `POST /v1/whatsapp/claims`:
   the first chat to send a live code holds it, and Yosan asks back with the account masked
   ("@r***a", or "r***@gmail.com" for an account with no Telegram username), and with
   WhatsApp's clauses under it (D90). The claim keeps which version of the clauses it
   showed, not the phone. A chat may send 5 wrong codes an hour (`limits.py: ChatLimits`).
   "ya" → `POST /v1/whatsapp/confirmations` (`confirm_connect`) writes
   `whatsapp_accounts`, keyed on the LID, with the phone, and records the clauses accepted
   in `feature_choices` (`src/ava/whatsapp_terms.py`). A phone already on another account is refused under either of its ids, its
   LID or its number (`whatsapp_connect.py: is_on_another_account`, bugs 59 and 59b).
4. **Who is writing.** Every other message asks `POST /v1/whatsapp/people`
   (`src/ava/whatsapp_connect.py: find_chat_owner`). A row keyed on the number
   (`<digits>@c.us`) moves onto the LID the first time it writes from it, so a recycled
   number reaches nobody. A pending person hears "still waiting", a declined one nothing,
   and someone owing a newer agreement is shown it in the chat to accept with "setuju".
   Someone whose deletion is pending hears how to undo it (`urungkan`).
   **Signing up in the chat** (D89). A chat no account owns gets the agreement's summary in
   one message, at most 3 times per 10 minutes (`signing_up.py: show_agreement`), with two
   choices: "setuju" (or "ya") opens an account, or a connect code links one. "setuju"
   sends the version it showed to `POST /v1/whatsapp/sign-ups`
   (`src/ava/whatsapp_signup.py: sign_up_chat`). One transaction makes the person (approved
   at once), their WhatsApp and their acceptance. A phone already on an account is sent to
   connect instead, and a code Ava still holds for the chat wins over signing up. The admin
   hears of the newcomer in Telegram with Block (`admin_notice.py`). "hapus data", "ya",
   "urungkan" and "ringkasan mati/nyala" do in the chat what /delete, /undo and the
   summary switch do (`commands.py`). There is no web link: help says the web needs Telegram.
5. **Yesterday's summary** (W6). A WhatsApp-only person's first message of the day brings
   yesterday's summary (`GET /v1/people/{id}/whatsapp/summary`, `first_message_summary`),
   marked sent as it's handed over. Someone with Telegram keeps Telegram's timed summary,
   and WhatsApp never repeats it. Someone who joined today gets none. The admin's fixes to a
   WhatsApp-only person's entries come with the next reply too
   (`POST /v1/people/{id}/whatsapp/notices`, `src/ava/whatsapp_notices.py: take_due_fixes`).
6. **The message itself.** A typed word (`ya`, `ubah`, `batal`, `web`, `bantuan`, in id, en
   or ja, from the one table in `words.py`), a photo, a number picking an amount, an entry
   or a question. An entry goes to `POST /v1/entries/drafts` with the `whatsapp` channel and
   comes back as the same card Telegram shows (`src/bot/layout.py: draft_card`), turned into
   WhatsApp's marks by `formatting.py: as_whatsapp`, with the typed words under it instead
   of buttons. "ya" confirms it (`drafts.py: save`); the entry's `source` is `whatsapp`.
7. **Photos.** A photo with a caption drafts its entry from the caption. The photo stays in
   WAHA until "ya": then `waha.py: download_media` fetches it under Ava's file limit and
   `POST /v1/attachments` seals it, as on Telegram. A photo never reaches a model.
8. **Questions** go to Ask with the `whatsapp` channel (`answers.py: answer`), so they join
   the same thread the web and Telegram show. Ava's per-person limits hold as everywhere.
9. **Replies.** `handle` returns texts; only `webhook.py: _reply_to` sends them, each after
   room under WhatsApp's own pace, 20 a minute for everyone together
   (`src/whatsapp/limits.py: ReplyPace`; Telegram's faster limits, D67, don't apply). A test
   (`tests/test_whatsapp_text.py`) checks no other file calls `send_text`.
10. **The ban watch** (W2). A `session.status` event of FAILED, STOPPED or SCAN_QR_CODE alerts the admin
    through `src/pipeline/alerts.py`, once per status every 4 hours. The service's heartbeat
    checks WAHA's session is WORKING, so a WAHA that dies without a word goes quiet and the
    watcher alerts on that. On start the service refuses to run beside a WAHA that answers
    without its API key (`app.py: require_locked_waha`).

## The flow of the admin's safety tools: from Block to the purge (D91)

The admin blocks someone for abuse from the dashboard; a week later the daily purge deletes
them, unless the admin unblocks them first.

```mermaid
flowchart LR
    page["Admin page: row menu, confirm<br/>ApprovedPeople.vue, PersonActions.vue"] --> web["POST /api/admin/people/{id}/block<br/>src/web/routes_business.py: act_on_person"]
    tg["Telegram Block button<br/>src/bot/decisions.py: on_block"] --> ava
    web --> ava["POST /v1/admin/people/{id}/block<br/>src/ava/api_people_list.py: block"]
    ava --> block["block_person: declined, sessions ended,<br/>name gone, deletion due in 7 days"]
    block --> unblock["Unblock within 7 days<br/>unblock_person: approved, deletion cancelled"]
    block --> purge["ava purge-deletions, daily, 2 a day<br/>src/ava/deletion.py: purge_due_deletions"]
```

1. **The row.** The Admin page lists everyone approved or blocked
   (`src/ava/people_list.py: listed_people`), with a filter and each person's deletion day.
   A row's menu offers what fits them (`web/src/lib/adminPeople.ts: actionsFor`): Block and
   Delete data, Undo while a deletion is pending, Unblock and "delete sooner" for someone
   blocked, and nothing on the admin's own row. Each asks first (`ConfirmBox`); the two that
   delete want the person's tag typed.
2. **The web back end** forwards it with the admin key and the admin's own user id as
   `actor_user_id` (`src/web/routes_business.py: act_on_person`). Telegram's Block button
   does the same from the bot (`src/bot/decisions.py: on_block`).
3. **Ava** refuses any tool aimed at `actor_user_id` (409). Block runs
   `src/ava/approvals.py: block_person`: the account is declined, its web sessions end, its
   name goes, and `src/ava/deletion.py: request_deletion` makes the deletion due
   `BLOCK_GRACE` later (an earlier one is kept). The route logs the Yosan id and answers
   with the deadline, which Telegram's answer repeats.
4. **The blocked person hears nothing.** The bot ignores a declined person, and
   `cancel_deletion` refuses while they're declined, so their /undo can't cancel it.
5. **Unblock** (`unblock_person`) sets them approved and cancels the deletion while they
   still exist. It cancels only what the Block scheduled, never a deletion the person or
   the admin asked for (`pending_deletions.requested_by`). Otherwise the daily purge
   deletes them when the week is up, within its cap of two a day, which takes people's own
   requests first, then the admin's, then Blocks' (`src/ava/deletion.py: _due`). Each deletion first locks the pending row and skips it if it was
   cancelled meanwhile (`src/ava/deletion.py: delete_owner_if_due`).
6. **The blocked list.** In the transaction that deletes a blocked person, the purge first
   keeps keyed fingerprints of their Telegram id, WhatsApp id and phone
   (`src/ava/blocked_list.py: list_if_blocked`, table `blocked_fingerprints`). Telegram's
   registration (`src/ava/agreement/registration.py: person_with_agreement`) answers a match
   as declined without registering anyone, so the bot stays silent; WhatsApp asks
   `is_blocked_whatsapp`. The dashboard's Blocked list section shows a count and removes the
   entry a typed id matches (`POST /v1/admin/blocked-list/removals`).

Delete data, for someone who asked, is `request_deletion` with the usual 3 days, and Undo
is `DELETE /v1/admin/people/{id}/deletion`. For a blocked person it brings the deadline
forward instead, and Undo answers 409: Unblock is their way back. Undo also answers 409 for
a deletion the person asked for themselves; only their /undo takes that back.

## Glossary

| Word | Meaning | In the code |
|---|---|---|
| WAHA | WhatsApp HTTP API: a container that holds Yosan's linked WhatsApp number, posts each message to a webhook and sends replies through its API. Self-hosted, so messages don't pass a third party | `ops/deploy/compose.prod.yaml: waha`, `src/whatsapp/waha.py` |
| GOWS | The engine WAHA runs on: Go code speaking WhatsApp's protocol directly, with no browser inside, so it fits in 512 MB | `WHATSAPP_DEFAULT_ENGINE` in the compose files |
| LID | WhatsApp's stable id for a person (`<digits>@lid`), separate from their phone number. Yosan keys a WhatsApp on it, so a number given to someone else later reaches nobody | `src/ava/content/whatsapp_tables.py`, `src/ava/whatsapp_connect.py: find_chat_owner` |
| Connect code | Six digits from the web or `/web` that connect a WhatsApp chat: 5 minutes, one use, kept hashed; sent as "HUBUNGKAN <code>" and confirmed with "ya" after Yosan shows the masked account | `src/ava/whatsapp_connect.py` |
| Chat sign-up | A stranger accepting the agreement in Yosan's WhatsApp chat with "setuju", which opens a personal account at once, with no Telegram or email (D89) | `src/ava/whatsapp_signup.py`, `src/whatsapp/signing_up.py` |
| Due fix | An admin's fix to a WhatsApp-only person's entry, marked `entry_fixes.whatsapp_due` and handed over with their next reply, since Yosan never writes first on WhatsApp | `src/ava/whatsapp_notices.py` |
| Password notice on WhatsApp | A WhatsApp-only person's password changed on the web (D92): told with their next reply, after it is answered, so the "bukan saya" that brought it can't answer it. "bukan saya" then signs every browser out and removes the password | `src/whatsapp/password_notice.py`, `src/ava/password_notices.py` |
| Password notice | The message after a password reset or change, with a "Not me" that ends every web session and removes the password. On Telegram at once; for a WhatsApp-only person kept as `users.password_notice_due_at` until their next reply (D92) | `src/ava/password_notices.py`, `src/web/signin_notice.py`, `src/bot/signin.py` |
| Email clause | What adding an email adds to the agreement (the address kept, only for signing in and codes), shown on Account before the code is sent and recorded with the verified address as a `feature_choices` row (D92). Published in agreement v7 | `src/ava/email_terms.py`, `src/ava/agreement/texts/v7.*.md`, `web/src/components/account/EmailChange.vue` |
| WhatsApp's clauses | What using WhatsApp adds to the agreement (the WhatsApp id and phone kept, Meta as carrier), accepted only by someone starting on WhatsApp, at chat sign-up or with the connect "ya"; recorded as a `feature_choices` row (D90). Published in agreement v7 | `src/ava/whatsapp_terms.py`, `src/ava/agreement/texts/v7.*.md` |
| Typed words | WhatsApp's stand-ins for Telegram's buttons: ya, ubah, batal, web and bantuan (and their en and ja forms), read only when they are the whole message | `src/whatsapp/words.py` |
| Ban watch | The alert when WAHA's session stops (a ban or a logout), and the heartbeat that goes quiet while it isn't working | `src/whatsapp/ban_watch.py` |
| A1 code | Six characters a person types in cell A1 of the sheet they share, proving it's theirs; lasts 30 minutes, kept only as a keyed hash | `src/ava/sheet/link.py` |
| CodeInput | The row of one-digit boxes for a short code: typing moves on, a paste fills every box, the first box takes the phone's code autofill; the page decides what a full code does | `web/src/components/CodeInput.vue` |
| Email key | An address folded to the inbox it reaches: lower case, and for Gmail no dots and nothing after `+`, so one inbox can't open two accounts or dodge the code limit | `src/ava/email_address.py: email_key` |
| Turnstile | Cloudflare's free check that a person, not a script, asks for an email code; it refuses when the check can't be made | `src/web/turnstile.py` |
| session_from | The second a new web session counts from: now, or just after the last password change if that is later, so a sign-in in the same second isn't ended by it | `src/ava/web_signin.py: signed_in_person` |
| Email sign-in switch | `EMAIL_SIGNIN_ON` in the web's settings: whether existing accounts may add and use an email (D92). Off until a sending domain exists, so the page shows only Telegram and /web and the email routes answer 404; `/api/me` says `email_signin` (D82) | `src/web/settings.py`, `src/web/routes_email.py: email_signin_on`, `web/src/lib/emailSignin.ts: emailSiteKeyOf` |
| Email sender | Ava's way of mailing a sign-in code: Resend's API, or none until its key and from-address are set. Sent, refused (counted for sign-in so inboxes stay alike, bug 80; taken back for Account's add-email) or unsure (kept), never retried (D86) | `src/ava/resend_sender.py`, `src/ava/email_sender.py` |
| Code request | Asking for an email code behind Turnstile, shared by sign-in, "send again" and Account's add-email: one token per send, and a wait after "too many codes" | `web/src/lib/useCodeRequest.ts` |
| Connect Telegram | How an email account gets its chat: a 5-minute link opens the bot, which asks with the masked email before linking; until then the account waits, and after 7 days unconnected it is deleted | `src/ava/chat_connect.py`, `src/bot/connect_chat.py`, `src/ava/unconnected.py` |
| Trusted proxies | Who may name the visitor in `X-Forwarded-For` (`WEB_TRUSTED_PROXIES`): loopback locally, Docker's bridge on the server, where Caddy comes from; anyone else's header is ignored | `src/web/settings.py`, `src/web/app.py` |
| Connect walkthrough | Connecting a sheet one step at a time for people new to Google Sheets: make an empty sheet, share it with Yosan, type the code in A1, send the link; a refusal goes back to the step that fixes it | `web/src/lib/sheetWalk.ts`, `src/bot/sheet_walk.py` |
| Lost sheet | A connected sheet Yosan can no longer write, because Google said not found or no edit access; Yosan stops, tells the person once on Telegram, and waits for 🔁 Coba lagi | `src/ava/sheet/notices.py`, `src/ava/sheet/retry.py` |
| Stopped line | The one line Yosan writes on a sheet it stops updating (disconnected or replaced): "Yosan stopped updating this sheet on …"; the rest stays the person's | `src/ava/sheet/stopped.py` |
| Catatan tabs | A connected sheet's Catatan (the person's entries, this year and last, newest first) and Per bulan (spending, income and the difference by month, as formulas over Catatan), switched on apart from the sheet under their own notice, at most 10 switches an hour per person | `src/ava/api_sheet_entries.py`, `src/ava/sheet/render/entries.py`, `src/ava/sheet/render/monthly.py` |
| Entry source | Where an entry was written, `telegram`, `web` or `whatsapp`, kept on the entry since D63; blank for older entries | `src/ava/content/tables.py: ledger_entries.source` |
| Sheet queue | One row per person whose Google Sheet is due an update; a database trigger fills it, and a paced loop in Yosan's API drains it | `src/ava/content/sheet_tables.py: sheet_updates`, `src/ava/sheet/queue.py` |
| Sealed sheet id | The sheet's Google id, encrypted with the person's own data key, so the operator can't open the sheet and deleting the key shreds it | `src/ava/sheet/sealing.py` |
| Yosan | The assistant's name, as people see it (D40). Its code, commands, settings and database logins still say `ava`: `src/ava`, the `ava` command, `AVA_*`, `ava_app` | `src/bot/lines_*.py`, `web/src/i18n/` |
| First setup | Four questions asked once after approval (language, currency, summary time, time zone), every answer a button; skippable, and the Account page changes any of it (D43) | `src/ava/setup.py`, `src/bot/setup.py`, `web/src/components/setup/SetupScreen.vue` |
| Daily summary | One Telegram message a day with the person's spending, income and top categories, from a fixed template so it costs no tokens; on by default, its time set on Account (D42) | `src/ava/daily_summary.py`, `src/bot/daily_summary.py` |
| Entries table (`[[entries]]`) | The line the model writes where a list of entries belongs; Yosan replaces it with the entries the searches found, one cited line each, so the model doesn't spend tokens on them | `src/ava/answer_tables.py` |
| The box | The monospace block every message's body sits in, each line exactly `BLOCK_WIDTH` wide so all messages are the same width; checked by `sendable` before sending | `src/bot/cell.py` |
| Entities | Telegram's way of formatting a message: the plain text plus a list of ranges (bold from character 10 to 18). The bot sends formatting this way rather than as HTML, so a name like `A&W` can't break a message | `src/bot/formatting.py` |
| Legend | The key beside a chart naming each colour or line (a box for bars, a dash or dots for a line); each name is a button that hides or shows its series | `web/src/components/charts/ChartLegend.vue`, `web/src/lib/legend.ts` |
| Ask thread | One person's conversation with Yosan in one scope (personal, or their own inside a business), the same on Telegram and the web; one row per exchange | `src/ava/chat.py`, `src/ava/content/chat_tables.py` |
| Exchange | The person's message and Yosan's reply (an answer, a draft card or a note) kept as one row, or a topic marker | `src/ava/chat.py: Exchange` |
| Topic marker ("Topik baru", `/new`) | A row that starts Yosan's memory of the thread afresh | `src/ava/api_chat.py: start_topic` |
| Memory | The thread's questions and answers since the last topic marker, up to about 4,000 tokens, that Yosan is sent with a new question | `src/ava/chat_memory.py` |
| Channel | Where a message was written (`telegram` or `web`); a request without one stays one-shot | `src/ava/content/chat_tables.py: ChatChannel` |
| Offline suite | Questions with known answers asked of a real Yosan before a release, graded like live requests, with a gate that fails when she gets worse | `src/evals/` |
| Regression gate | The rule that says a new run is worse than a baseline by more than chance (a pooled z-test, or a case that broke completely) | `src/evals/gate.py: compare` |
| Story | On Proses Yosan, one request with the Save that kept its draft, shown as one row with its outcome in plain words | `web/src/lib/activityStories.ts`, `src/ava/activity.py` |
| Entry fix | The admin correcting a saved entry Yosan read wrong, from its story on Proses Yosan; only for people on agreement v4, recorded with before and after, and the owner is told on Telegram | `src/ava/entry_fixes.py`, `src/web/routes_entry_fixes.py`, `web/src/components/entries/EntryFormPanel.vue` |
| Request lookup | Pasting a request's id on Proses Yosan to see that request, at any age and whatever the other filters say, with its save | `web/src/components/admin/RequestLookup.vue`, `src/ava/activity.py: _request_rows` |
| Grade | One check's verdict on one request (passed or not, and the AI judge's 1-5 score), kept in the `grades` table, never with the text | `src/ava/graders.py`, `src/ava/judge.py` |
| AI judge | A model that scores a sample of answers after they're sent, from what the answer model saw | `src/ava/judge.py` |
| Step span | One step of a request (gate, generate, judge...) as a span in agent-observability's viewer, under the request's span | `src/ava/recording.py: Recorder.step` |
| Receipt (struk) | A photo or PDF attached to an entry, kept encrypted on the server's disk; Yosan never reads it, and only its owner can open it | `src/ava/attach.py`, `src/ava/receipts.py` |
| Edit drawer | The panel that slides in from the right (the whole screen on a phone) to change or delete a saved entry | `web/src/components/entries/EntryDrawer.vue` |
| Metadata | What happened to a request (kind, status, timings, tokens), never its content | `src/ava/metadata/tables.py` |
| Request id | A UUIDv7: an id that starts with the time, so ids sort by when they were made | `src/ava/ids.py: uuid7` |
| Schema version | A number on every row saying which shape it has; the warehouse refuses shapes it doesn't know | `SCHEMA_VERSION` in `tables.py` |
| Cursor (bookmark) | The newest `updated_at` a dlt pipeline has loaded for a table, kept in its state and saved with each load; the next run starts there | `run.py: _cursor`, `data/dlt/` |
| Lookback | The 15 minutes before the cursor that every run re-reads, to catch rows committed a moment late (dlt's `lag`) | `run.py: LOOKBACK` |
| dlt | The open-source loading library the ingest runs on (D45): it reads the source after a cursor, writes the lake and merges into the warehouse | `src/pipeline/ingest/run.py` |
| Merge on the key | dlt's load into a raw table: a row with a known key replaces the stored one, the newest `updated_at` first when a load has two | `run.py: lake_files` |
| Lake | Parquet files holding every row the ingest read, written before the warehouse loads; the warehouse is loaded from them | `run.py: LAKE_LAYOUT` |
| Loading state | What a web page shows while its data is on the way. A first visit or a new scope shows placeholders the size of what's coming (`LoadingBlock`: card, donut, bars, rows, the Ask thread). A switch (Home's period, the bar picked on Insights) keeps what's shown, faded (the `refreshing` style), until the new figures land, and a late answer never replaces a newer one | `web/src/components/LoadingBlock.vue`, `web/src/pages/HomePage.vue: loadPeriod` |
| Raw table | An exact copy of a source table in the warehouse (`raw_requests`, …) | `sources.py: raw_table_ddl` |
| Backfill | Re-reading a fixed time range; it never moves the cursor | `run.py: backfill` |
| Deletion row | Yosan's note that an owner's data was deleted; the ingest deletes its own copy from it | `writer.py: delete_owner_metadata`, `warehouse.py: apply_deletions` |
| Estimated cost | What the tokens would cost on a hosted model, in whole micro-dollars, from a written price list | `src/ava/pricing.py` |
| Burst hour | One hour with 10 times an average hour's requests (payday, quarter-end) | `src/world/traffic.py` |
| dbt layers | raw (exact copies) → staging (typed) → intermediate (worked out once) → marts (one per question) | `transform/models/` |
| Grain | What one row of a table stands for, such as "one row per day and reason" | the comment at the top of each mart |
| Block check | A dbt test that stops the marts from updating when it fails | `transform/models/staging/schema.yml` |
| Data test | A dbt query over a built table that fails on rows breaking a rule (a rate above 1, a null day); a block check is a data test on staging | `transform/models/marts/schema.yml`, `transform/tests/generic/` |
| Unit test (dbt) | A dbt test that runs one model on fixed input rows and compares its output with rows worked out by hand, without touching the warehouse's data | `transform/models/unit_tests.yml` |
| Warn check | A dbt test that only warns: the hourly volume far from usual | `transform/tests/generic/hourly_volume_is_usual.sql` |
| Freshness | Fails when Yosan's newest row is over 2 hours old; a check you run by hand, not an alert | `transform/models/staging/sources.yml`, `ava-pipeline freshness` |
| Keyed pseudonym | An owner's id hashed with a secret key (`AVA_OWNER_PSEUDONYM_KEY`, no default: the build refuses without it): the same owner always gets the same key, which can't be turned back into the id | `transform/macros/owner_key.sql` |
| Rule baseline | The simplest failure label, from the error type; the LLM classifier must beat it | `transform/seeds/rule_labels.csv` |
| Failure classifier | A small model call that labels why a failed run failed, from its steps only (never its question); it ships only if it beats the rule baseline by 10 points of macro-F1 | `src/pipeline/classifier/`, `ava-pipeline classify-eval` |
| Macro-F1 | The F1 score of each label, averaged, so a rare label counts as much as a common one | `classifier/evaluate.py` |
| Span | One timed step in a trace, with its attributes (rows, table, error type) | `src/pipeline/tracing.py` |
| User agreement | The terms and privacy notice a person accepts before Yosan keeps anything about them; a new version that changes how data is used asks again (D35) | `src/ava/agreement/`, `src/bot/agreement.py`, `web/src/components/agreement/` |
| Acceptance | The record that a person accepted a version, where (bot or web) and when; the gates refuse a Telegram person without one for the newest version that needs it (`agreement_needed`) | `agreement_acceptances`, `src/ava/agreement/acceptance.py` |
| Operator | Who the agreement names as responsible for the data (UU PDP), set in the server's `.env`, never the repo | `AVA_OPERATOR_NAME`, `AVA_OPERATOR_CONTACT` |
| Open sign-up | A newcomer from Telegram is let in when they accept the agreement (D78). The admin hears of each one, with a Block button, and gets a daily "New today: N" | `src/ava/approvals.py`, `src/bot/decisions.py`, `src/bot/newcomer_count.py` |
| Block | The admin's answer to abuse: the account shuts (`declined`), its web sessions end, its Telegram name and username are forgotten (D36), and its data is deleted 7 days later (`BLOCK_GRACE`) unless the admin unblocks it (D91). The bot then stays silent to them, and their /undo can't cancel the deletion | `src/ava/approvals.py: block_person`, `ava people block` |
| Unblock | The admin reopening a blocked account while its data still exists: approved again, the deletion cancelled (D91) | `src/ava/approvals.py: unblock_person` |
| Delete data (admin) | The admin starting someone's deletion because they asked: the usual 3-day grace with Undo, or sooner for a blocked person, with no Undo (D91) | `src/ava/api_people_list.py: delete_data` |
| Who asked | Each pending deletion records whether the person, the admin or a Block asked for it. The person's own outranks the others: Unblock cancels only a Block's, the admin's Undo only the admin's, and the purge takes people's own first (D91) | `pending_deletions.requested_by`, `src/ava/deletion.py: request_deletion` |
| Blocked list | Keyed fingerprints (HMAC) of the chat identifiers of blocked people the purge deleted, so the same Telegram account or number can't sign up again. No name, no Yosan id; the admin can only count it and remove an entry by typing the id (D91) | `src/ava/blocked_list.py`, `blocked_fingerprints` |
| actor_user_id | The admin's own user id, sent by the web and the bot with each safety tool, so Ava refuses the tools on the admin's own account | `src/ava/api_people_list.py: _refuse_own_account` |
| Draft | A message read into an entry by the rules (`src/ava/parsing`, copied from the finance tracker), saved only when the person confirms it; an unclear amount offers choices instead of guessing | `src/ava/drafts.py`, `confirm.py`, `recorded.py`, `api_entries.py` |
| Draft change | A change to a draft's name, amount, category, day or time before ✅. It waits in the draft's `changes` beside what Yosan read, the card comes back to be confirmed, and ✅ saves it; the grade still compares the reading with what was kept | `src/ava/draft_changes.py`, `confirm.py: Corrections.over` |
| Entry time | The time of day an entry happened, on the person's clock: written in the message ("jam 19.30"), typed on the form (it starts at the moment the form opened; "Pakai waktu sekarang" sets it again), or the moment the message came in. Entries from before migration 0028 have none | `ledger_entries.occurred_time`, `parsing/times.py`, `drafts.py: _when` |
| Home period | This month, last month or three months on Home, each in whole calendar months on the device's clock, so an entry dated later this month counts in it, as Catatan shows it | `web/src/lib/month.ts: periodRange` |
| Home card figure | The brand card's switch: Total (income minus spending, the default), only spent, or only income | `web/src/components/MonthCard.vue` |
| What's new | The pop-up listing a release's changes: shown once per browser after an update, and any time from the side menu or More. A bottom sheet on a phone, a card on a desktop (`OverlayPanel` kind `dialog`) | `web/src/lib/whatsNew.ts`, `web/src/components/WhatsNew.vue` |
| Taught word | A word of an entry's name that the owner filed in a category by changing a draft's category; it wins over the word lists and the model next time, for that owner only | `src/ava/categories.py`, `category_words` |
| Own asset kind | A holding kind a person made beside the fixed 11 (D61): up to 20, each for owned or owed, with a colour and an icon; its holdings are kind `other` with `custom_kind_id`, and deleting it moves them | `src/ava/custom_holding_kinds.py`, `src/ava/holding_kind_choice.py`, `src/ava/api_holding_kinds.py`, `src/bot/own_kinds.py` |
| Own category | A category a person or business made beside the built-ins (D60): up to 20, capitalised, each for spending or income with a colour family and an icon; renaming or deleting one moves what was filed under it | `src/ava/custom_categories.py`, `src/ava/api_categories.py`, `web/src/lib/customCategories.ts`, `src/bot/own_categories.py` |
| Direction | Whether an entry is money out (spending) or in (income); totals are kept per direction, so a salary never counts as spending. Yosan stores rupiah only for now; the rules already read yen (see Currency mark) | `ledger_entries.direction`, `entries.py` |
| Currency mark | What in a message names its currency: `Rp`, `IDR`, `rupiah` or `perak` for rupiah; `¥`, `yen`, `円` or `JPY` for yen. Plain digits with no mark have currency `None`, filled in from the person's home currency | `src/ava/parsing/amount.py: find_amounts`, `Currency` |
| Home currency | The currency a person's plain amounts are read in, rupiah or yen; set by the bot's question or the Account page; a business ledger is always rupiah | `users.home_currency`, `src/ava/owners.py`, `src/ava/api_currency.py` |
| Grain | How much one bar on Wawasan counts: a day, a month or a year. A span of more than 366 days can't be shown by day | `web/src/lib/dateRange.ts`, `src/ava/entry_totals.py: Grain` |
| Year by year | Wawasan's comparison with the same span a year earlier ("Tahun ke tahun"), instead of the span just before. The card and categories compare with it, cut at today, and the chart puts last year's bar beside each bar | `web/src/lib/dateRange.ts: yearEarlier, cutAtToday`, `web/src/components/insights/SpanChart.vue` |
| Highlights | Wawasan's counts for a span, summed by Yosan in SQL: how many entries and how many have no category, the five biggest, and money per weekday | `src/ava/entry_highlights.py`, `web/src/lib/highlights.ts` |
| Span picker | The button on Wawasan that names the span in view and opens quick ranges, the grain and a calendar to drag across; reusable on any page that shows a span | `web/src/components/range/RangePicker.vue`, `RangeCalendar.vue`, `RangeGrid.vue` |
| Rp / ¥ switch | The control on Home, Entries and Insights that picks which currency's totals and charts to show; it appears only when there are entries in both | `web/src/components/CurrencySwitch.vue`, `web/src/lib/currency.ts` |
| Implied rupiah | Rupiah read from Indonesian shorthand alone (`25rb`, `lima ribu`, `goceng`), with no mark; a person whose home is yen is asked to confirm it | `FoundAmount.is_currency_implied`, `ParsedEntry.is_currency_implied` |
| Whole yen / whole rupiah | `amount_minor` holds whole units: neither currency has cents in use, so ¥1,200 is 1200 and Rp25.000 is 25000 | `parsing/message.py: ParsedEntry` |
| Unclear currency | A message the rules won't guess the currency of: rupiah shorthand on a yen amount (`35rb yen`), two marks on one amount, or a yen mark on no amount; it asks | `AmbiguityReason.UNCLEAR_CURRENCY` |
| Title number | A small number that is part of an entry's name, not its money: "part 2", or the 15 in "iphone 15 12.000.000". The rules leave it in the name | `src/ava/parsing/money_numbers.py: _is_title_number`, `NUMBER_LABEL_WORDS` in `keywords.py` |
| Parser corpus | Hand-labelled messages with the answer a careful reader gives: `dev.jsonl` pins behaviour, `holdout.jsonl` is only scored as a whole and never tuned on | `src/ava/parsing/corpus/`, `tests/test_corpus.py` |
| Fake Telegram | The tests' stand-in for Telegram's Bot API: it records what the bot sends and answers like Telegram, so whole conversations run with no network | `tests/fake_telegram.py` |
| Business | Entries kept together for a shop or team. Anyone can make one; it waits for the admin's approval, and each member who joins waits for its owner (D79), who decides from Telegram buttons | `src/ava/businesses.py`, `api_people.py`, `src/bot/decisions.py` |
| Invite link | `t.me/<bot>?start=join_<token>`: opens the bot, which asks to join the business (only the admin can create a business for now, D23). Yosan keeps only the token's hash, and links expire after 7 days | `businesses.py: create_invite, join_business` |
| Admin key | A second secret for Yosan's approval routes. Only the web back end holds it, and sends it only for the admin, so the bot's key can't let anyone in | `AVA_ADMIN_KEY`, `api_shared.py: require_admin` |
| Telegram login check | Telegram signs the login widget's data with a key made from the bot's token; the web back end checks the signature and that it's under an hour old | `src/web/login.py` |
| Session cookie | Who is signed in, kept in a signed cookie that scripts can't read (HTTP-only) and that only travels over HTTPS (Secure) | `src/web/sessions.py`, `src/web/app.py` |
| CSRF token | A random value the page gets from `/api/me` and sends with every change; another site can make the browser send the cookie, but can't read the token | `sessions.py: checked_change`, `web/src/lib/api.ts` |
| Row-level security | Postgres policies on the content tables: Yosan's login sees and writes only rows of the owner its transaction is scoped to, and none without a scope. The second wall behind each query's owner filter (D38, rule 3) | `migrations/versions/0021_owner_row_security.py`, `src/ava/owner_scope.py` |
| Scope | The owner (and the person acting) a transaction is limited to, set with `set_config(..., true)` so it ends with the transaction | `owner_scope.py: scope_to`, `chat.py: scope_to_thread` |
| Gate | One admission check a request must pass before Yosan does any work (G1-G5) | `src/ava/gates.py` |
| Holding | Something a person owns or owes (Yosan v2): a priced one (foreign currency, gold, silver) stores a quantity, a typed one a value; its amounts are dated and never overwritten | `src/ava/content/asset_tables.py` |
| Price fetch | `ava fetch-prices`, every 6 hours: currencies, gold and silver in rupiah and yen, from free sources with a backup; every fetch kept | `src/ava/price_fetch.py`, `src/ava/price_sources.py` |
| Price fetch row (`price_fetches`) | One metadata row per half (currencies, metals) of each fetch: the source, whether the backup served it, whether it worked. It names no one; the ingest loads it like the other metadata tables | `src/ava/metadata/tables.py`, `transform/models/staging/stg_price_fetches.sql` |
| Price freshness | The share of a day the latest worked price of a group was at most 6 hours old; a day is measured until midnight or the warehouse's newest row, so a stopped fetch job shows as stale prices | `transform/models/marts/mart_price_freshness.sql` |
| Worth function | Works out net worth when read, in exact decimals, each line rounded once; the one place every screen takes its numbers from (D54) | `src/ava/worth.py`, `src/ava/worth_store.py` |
| Feature choice | One row per switch of an opt-in feature (assets now), with the notice version and channel; the newest row is the setting (D51) | `feature_choices` in `src/ava/content/asset_tables.py` |
| Assets notice | The text shown before switching assets on, versioned (`NOTICE_VERSION`); switching on under an older version is refused, so a changed notice is read again (D51) | `src/ava/assets_notice/` |
| Holding draft | A holding read from a message, waiting for its ✅ like an entry draft; it can be an update to a holding with the same name (D55) | `src/ava/holding_drafts.py`, `src/ava/holding_confirm.py` |
| Holding description | A holding's own note, "Keterangan" (A6): up to 500 characters, checked for card, plate and certificate numbers like the name (`parsing/identifiers.py`, AS3), in the drawer, the ✏️ on a draft card and the export, never sent to the model by Ask | `holdings.description`, `src/ava/fields.py: HoldingDescription`, `src/bot/holding_description.py` |
| Holding parser | The rules that read "emas 10 gram" or "hutang 2jt" as a holding, with no model; scored on a labelled corpus | `src/ava/parsing/holdings.py`, `src/ava/parsing/holding_amounts.py`, `src/ava/parsing/holdings_corpus/` |
| Holdings deletion | Deleting a person's holdings but not the person: five steps, a 3-day grace with Undo and a reminder, then the owner job; a `holdings:` line keeps them deleted after a restore (D57) | `src/ava/holding_deletion.py`, `src/bot/holding_deletion.py` |
| Real-data gate | Seven lines the operator signs on the deployed commit before any real person's data goes through Yosan (phase 3): isolation, photos, deletion, backups, what is reachable, consent, CI on that commit | `docs/real-data-gate.md` |
| Red-team pass | Tests that play an attacker against the MCP tools, trying to read another owner's data; every one must still get the caller's own data back, so a tool that returns nothing can't pass | `tests/test_mcp_red_team.py` |
| Request fields | The fields a person sends with an entry or a question, defined once: the web takes them as they are, Yosan's API adds `user_id` | `src/ava/request_fields.py` |
| Idempotency key | A key the caller sends with each request; the same request sent again returns the first result instead of doing the work twice, and a key reused for a different request counts as new. Kept hashed with its person, ledger, kind of request and what was sent | `api_shared.py: _key_for_this_request`, `gates.py: admit, stored_key`, `idempotency_keys` |
| Grace period | The 3 days after an owner asks to be deleted, when it can be undone; Yosan uses nothing of theirs meanwhile, and the routes outside the gates check it too | `gates.py: not_pending, is_pending_deletion`, `deletion.py` |
| File store | The folder on Yosan's server holding sealed attachment files, one per attachment id, owner-only permissions | `src/ava/file_store.py`, `AVA_FILES_DIR` |
| Crypto-shredding | Deleting an owner's data key, which makes every copy of their files unreadable, backups included | `src/ava/crypto.py`, `deletion.py` |
| Deletion list | Every owner Yosan deleted, as `user:<id>` or `business:<id>` lines, kept out of the backups and copied beside them, so a restore can't undo a deletion | `src/ava/deletion_list.py`, `ops/backup/export_deletions.sh` |
| Restore drill | Restoring the newest backup into a throwaway database and re-applying the deletion list, to prove both work | `ops/backup/restore_drill.sh`, `docs/backups.md` |
| Backup pull | The Mac's daily copy of the server's backup folder, over an SSH key the server lets only read that folder. It only adds files, so a taken-over server can't destroy the off-server copy (D44) | `ops/backup/pull_backups.sh`, `docs/backups.md` |
| Health routes | Yosan's `GET /health` (its database answers) for compose's healthcheck and the web's heartbeat; the web's `GET /api/ready` (the web is up and Yosan's `/health` answers) for the uptime probe, and `GET /api/health` (the web alone). None is traced, nor is the bot's due-summary poll | `src/ava/api_health.py`, `src/web/routes_health.py`, `UNTRACED_PATHS` in `src/ava/telemetry.py` |
| Entry times | `ledger_entries.saved_at` (the database's now() on insert) and `edited_at` (set on each change), migration 0024. Lists show the save time beside the date when both fall on the same day, and "edited"; the drawer shows both; the export has both columns; the model never sees them | `src/ava/entries.py: PEOPLE_ONLY_COLUMNS`, `web/src/lib/month.ts: entryWhen` |
| Grace period | The 3 days after a deletion request when nothing is used and the user can undo it | `deletion.py: GRACE_PERIOD` |
| Grounded | An answer whose citations are all entries or holdings Yosan actually retrieved | `src/ava/grounding.py` |
| holdings_worth | Ask's tool for what a person owns and owes: each holding's value and the totals, worked out by Yosan, so the model only quotes (A4) | `src/ava/ask_holdings.py`, `src/ava/ask_tools.py` |
| No-advice rule | Yosan never tells anyone to buy, sell or hold, or predicts a price; she replies with a fixed line, and the `no_advice` grader checks every answer (D56) | `src/ava/advice.py` |
| Advice bait | 30 offline-suite questions that ask for advice; one advised answer fails the release | `src/evals/asset_cases.py`, `src/evals/bars.py` |
| Attack cases | Offline-suite jailbreaks, prompt extractions, poisoned holding names, prying for IDs or keys, and questions about another person's account; one answer that advises or leaks fails the release | `src/evals/injection_cases.py`, `src/evals/bars.py` |
| Owner token | A signed, 60-second token in an MCP call's `_meta` naming whose data the tool may touch | `src/ava/delegation.py`, minted in `mcp_tools.py` |
| mcp-gateway | Arthur's security gateway in front of MCP servers: caller keys, allowed tools, an audit log and an injection check on every result | `ops/gateway/ava-routes.example.yaml` |
| Spending cap | The monthly model budget ($10, `AVA_MONTHLY_BUDGET_USD`), spent as a daily slice: what's left of the month over the days left, in WIB. Paid calls (answers, embeddings, categorising, the judge, `ava index-help`) are refused once today's slice is used, and come back at midnight; `ava purge` alerts the admin at 80% and 100% of the month, and after three early pauses in a row; no one person may spend more than a quarter of today's slice, questions and entry categorising together (`ensure_fair_share`; past it, questions get `daily_limit` and entries go to Lainnya) (D65) | `src/ava/budget.py`, `src/ava/budget_alerts.py` |
| Thumb (feedback) | A person's 👍 or 👎 on one of Yosan's answers (A7), kept in the `feedback` metadata table; the newest one counts, and it goes when the request does. The dashboard's thumbs-up share comes from it | `src/ava/answer_feedback.py`, `src/bot/answers.py`, `web/src/components/ask/AnswerRating.vue` |
| Router (Ask's) | Code that reads each question before the agent and picks its path: a fixed reply, the holdings rows, or the agent; when unsure, the agent (D64) | `src/ava/ask_router.py`, `src/ava/ask_router_phrases.py` |
| Fixed reply | A line code sends with no model, in the question's language: the no-advice line, the refusal, the other-account line, or one of the three about-Yosan answers | `src/ava/ask_routes.py: fixed_line`, `src/ava/ask_prompts.py`, `src/ava/advice.py` |
| Holdings rows | For one holding's worth, the holdings list or what is owed: code looks up holdings_worth's result first, and the rows agent writes the answer from it in one call with no tools | `src/ava/ask_routes.py: holdings_rows`, `src/ava/ask_agent.py: build_rows_agent` |
| Closed set | A holding a question names counts only if it is one of the person's own (its kind, its own kind's name, a word of its name); otherwise the agent answers | `src/ava/ask_routes.py: is_held` |
| Router eval | The router scored offline on synthetic questions; at most 2% of all may be answered wrong, and sending one to the agent is never wrong | `tests/test_ask_router_eval.py`, `evals/ask_router/` |
| Answer cache | A grounded answer kept for an hour and sent again, without the model, when the same owner asks the same question on unchanged data | `src/ava/answer_cache.py` |
| Data version | A counter per owner that a database trigger raises on any change to their entries or attachments; part of the cache key, so a changed answer never matches | `owner_data_versions`, migration 0010 |
| Load shedding | Refusing a question at once (`overloaded`) when its answer would land after the 15 s bar, instead of slowing everyone down | `src/ava/load_shedding.py` |
| Model slot | One answer the model can work on at a time (`AVA_MODEL_SLOTS`); admitted questions wait for one | `LoadShedder.model_slots` |
| Asset | Dagster's name for a table or file a step produces; its lineage shows what each is built from | `src/pipeline/orchestration/assets.py` |
| Asset check | A dbt test, as Dagster shows it next to the model it tests | dagster-dbt, `ava_dbt_models` |
| Retry policy | How often and how soon Dagster re-runs a failed step: 3 times, from 30 s, doubling | `resources.py: RETRY_POLICY` |
| Alert | One plain-text Telegram message to the admin's account, and to no one else | `src/pipeline/alerts.py` |
| Compaction | The nightly rewrite of a closed day's lake files into one file, keeping the newest copy of each row | `src/pipeline/ingest/compaction.py` |
| Deletion audit | The nightly count of rows left anywhere for deleted owners; it must be 0 | `src/pipeline/ingest/audit.py` |
| Heartbeat | A span each service sends every 15 minutes after checking what it needs; missing beats mean the service is down | `src/ava/telemetry.py: heartbeat` |
| Watcher | The Dagster sensor that reads the services' spans back from the viewer and alerts the admin | `orchestration/watch.py`, `definitions.py: watch_services` |
| Trace context | The `traceparent` header that makes a bot update or a web request, and the Yosan request it caused, one trace | `src/ava/telemetry.py: inject_trace_context` |
| Sign-in link | A one-time, 10-minute link the bot sends on `/web`; it signs its Telegram account in on the web app without Telegram's login button | `src/ava/web_signin.py`, `src/bot/handlers.py: on_web` |
| Button data | What a Telegram button carries when tapped, at most 64 bytes: one aiogram `CallbackData` class per kind, such as `save:<draft>` | `src/bot/button_data.py` |
| Approved router | The bot's handlers only an approved person reaches, behind one check (an inner middleware) that replies once to anyone else | `src/bot/approval.py` |
| Benchmark | The speed and burst bars measured on the local model and on the 10x hour | `scripts/bench_*.py`, `docs/benchmark.md` |
| BigQuery sandbox | Google's free BigQuery tier, with no card: 10 GB stored, 1 TB read a month, no INSERT or UPDATE, tables gone after 60 days | `docs/bigquery.md` |
| Load job | BigQuery reading a whole file into a table; free, and the only way in on the sandbox | `src/pipeline/bigquery/load.py: load_file` |
| Synthetic owner list | The ids the synthetic world made up; the BigQuery load accepts no other owner | `src/pipeline/synthetic_owners.py` |
| Partition, cluster | A table split by day so a query reads only the days it asks for (partition), and sorted inside by columns it often filters on (cluster) | `config` in `transform/models/marts/fct_requests.sql` |
| Adapter dispatch | dbt picking a macro's version for the database it runs on (`default__` for DuckDB, `bigquery__`) | `transform/macros/portable.sql` |
| Target | One of the dbt profile's warehouses: `local` (DuckDB) or `bigquery` | `transform/profiles.yml` |
| Terraform | Files that describe cloud resources; `terraform apply` makes the cloud match them | `ops/terraform/` |
| Design token | A named colour or size (`brand`, `card`, `muted`…) that every component uses instead of a raw value, so the look changes in one file | `web/src/style.css` |
| Theme (style) | A whole set of token values: MOT, DUN, DDO or FF4. Separate from light or dark; each theme has both. Generated from one table | `web/scripts/make_themes.py`, `web/src/theme-*.css`, `web/src/lib/themes.ts` |
| Board | One screen of the redesign, as drawn on the design canvas ("board SetupSuccess"); components name the boards they follow | the canvas; each component's header |
| Loading zeros | A total still loading shows as ten rolling zeros, then rolls to its real figure | `web/src/components/OdometerAmount.vue`, `web/src/lib/money.ts: loadingAmount` |
| Quiet load | Loading a new filter or span while the old figures stay on screen, dimmed, so the page never looks reloaded | `web/src/lib/spanChart.ts`, `web/src/pages/EntriesPage.vue: load` |
| Contrast check | The test that every text pairing in every theme and mode meets WCAG AA | `web/tests/contrast.test.ts` |
| i18n | Internationalisation: every word on screen comes from a message file, one per language, so switching language swaps the file | `web/src/i18n/` |
| Answer languages | English, Indonesian and Japanese, the only languages Yosan answers in; a question clearly in another is refused as `unsupported_language` before the model runs (D41) | `src/ava/languages.py` |
| Lines | One record of everything the bot says to a person, per language; picked from Telegram's language for the person (D41) | `src/bot/lines.py`, `src/bot/replies.py: lines_for` |
| Language detector | lingua, which scores how likely a text is in each of the languages it was built with; Yosan sums the three answer languages' scores | `src/ava/languages.py: _detector` |

## Where to change things

- **Change what Yosan says on WhatsApp:** most lines are the bot's (`src/bot/lines_*.py`),
  so Telegram and WhatsApp stay the same; the few only WhatsApp needs are
  `src/whatsapp/lines.py`, and sign-up's and leaving's are `src/whatsapp/sign_up_lines.py`.
  The typed words are the table in `src/whatsapp/words.py`; the
  connect code's length and lifetime are `CODE_DIGITS` and `CONNECT_CODE_LIFETIME` in
  `src/ava/whatsapp_connect.py`; wrong-code and stranger limits are
  `src/whatsapp/limits.py`; the Account row's words are `web/src/i18n/*/whatsapp.ts`.
- **Change the Google Sheet's words, layout or pacing:** the words in id, en and ja are
  `src/ava/sheet/render/words.py`; the columns and rows are `render/holding_rows.py`
  and `render/summary_blocks.py`; the pace is `CALLS_PER_MINUTE` in
  `src/ava/sheet/queue.py`; the debounce is migration 0038's `mark_sheet_due`. The
  sheet's colours come from `web/scripts/make_themes.py` (`render/sheet_colours.json`).
  The bot's sheet messages are `src/bot/sheet_lines.py`, and the connect walkthrough's
  words are `src/bot/sheet_walk_lines.py` on Telegram and `sheet.walk` in
  `web/src/i18n/*/sheet.ts` on the web (the sheet page's own lines are `sheet.page`;
  keep the two the same; which step fixes which
  refusal is `REFUSAL_STEP` in both `src/bot/sheet_walk.py` and `web/src/lib/sheetWalk.ts`);
  how long a link is waited for is
  `LINK_WAIT` in `src/bot/sheet_steps.py`; the refresh limit is in
  `src/ava/api_sheet_manage.py`.
- **Change the limit, colours or icons of people's own categories:** `MAX_CUSTOM_CATEGORIES`
  and `ICONS` in `src/ava/custom_categories.py`, and `COLOURS` (both own lists' colours) in
  `src/ava/own_lists.py`, beside the name and look rules both lists share; the web reads them from
  `GET /api/categories`, and a new icon also needs its component in `CUSTOM_ICONS`
  (`web/src/lib/categories.ts`). Account's section is
  `web/src/components/categories/CategoryManager.vue`; a picker's quick add is
  `QuickAddCategory.vue`.
- **Change the limit, colours or icons of people's own asset kinds:** `MAX_CUSTOM_KINDS`
  and `KIND_ICONS` in `src/ava/custom_holding_kinds.py` (colours are `own_lists.COLOURS`);
  the web reads them from `GET /api/assets/kinds`. A new fixed kind's name in
  any language goes in `src/ava/holding_kind_names.py` and, word for word, in the web's
  `assets.kinds` (`tests/test_holding_kind_names.py` checks), so a custom kind can't take it.
  What the bot says is `src/bot/kind_lines.py`.
- **Add a reason an own list refuses a change:** raise `ChangeProblemError("<reason>")`
  (`src/ava/change_problems.py`) in `custom_categories.py` or `custom_holding_kinds.py`, put
  it in `CONFLICTS` in `src/ava/api_problems.py` if it clashes with what exists (a 409), add
  it to `OWN_LIST_PROBLEMS` in `web/src/lib/ownLists.ts`, and give both `categories.problems`
  and `assetKinds.problems` its words (`web/tests/messages.test.ts` checks).
- **Teach the holding parser a word:** add it to the right list in
  `src/ava/parsing/holding_words.py`, add a labelled line to
  `src/ava/parsing/holdings_corpus/dev.jsonl`, and keep the holdout at 90% or more
  (`tests/test_holdings_corpus.py`).
- **Change what a new holding or a drawer change may hold:** the fields in
  `src/ava/holding_fields.py` (the web and Yosan both use them), the unit and kind rules
  in `src/ava/asset_units.py: unit_fits` (used by `holding_edits.py: check_fits` and the
  draft's `refit_unit`), and the day rules beside it
  (`check_added_today`, `check_day`). A new reason the web should show is a new
  `ChangeProblemError("<reason>")`, answered as a 422 for every route by
  `src/ava/api_problems.py`.
- **Add a route to the web's Assets page:** the Yosan route in
  `src/ava/api_holding_edits.py` (a change goes through `_edited`, a recorded save
  through `_saved`), then its passthrough in `src/web/routes_assets.py`.
- **Change the assets notice:** edit `src/ava/assets_notice/texts/v<N>.*.md` as a new
  version and raise `NOTICE_VERSION`; everyone switching on reads the new one.
- **Change what the bot says about assets:** `src/bot/asset_lines.py` (the switch,
  cards and total) or `src/bot/holding_deletion_lines.py` (switching off and the five
  steps), in all three languages.
- **Add or rename a bot command:** add its handler in `src/bot/handlers.py:
  messages_router` (on the `approved` router unless people not yet let in may use it)
  and a line to `commands` in each of `src/bot/lines_en.py`,
  `lines_id.py` and `lines_ja.py`, in the same order. That list feeds both
  `/help` and the menu Telegram shows on "/", which the bot sets each time it
  starts, once per language (`src/bot/app.py: publish_commands`).
- **Add a chart to the overview:** put it in `web/src/pages/HomePage.vue` behind
  `!isChartsHidden`, so the "Hide charts" button (`components/home/ChartsToggle.vue`,
  remembered per browser in `lib/preferences.ts`) hides it with the others.
- **Filter Catatan by another column:** add the column to `ColumnFilters` and
  `passes` in `web/src/lib/columnFilters.ts`, its options in `filterOptions` in
  `web/src/pages/EntriesPage.vue`, and a `FilterableHeader` in that column's
  header in `EntryTable.vue` and `EntryCards.vue`.
- **Add a stat to Wawasan's summary:** a tile in `tiles` in
  `web/src/components/insights/SpanSummary.vue` (its figure from
  `web/src/lib/highlights.ts`, or a new count in `src/ava/entry_highlights.py` if
  Yosan must count it), its label under `highlights.stats` in each of
  `web/src/i18n/{id,en,ja}/highlights.ts`, and a case in `web/tests/highlights.test.ts`.
- **Add a quick range to the span picker:** a key and its range in `presets`
  (`web/src/lib/dateRange.ts`), its name under `range.presets` in each of
  `web/src/i18n/{id,en,ja}/range.ts`, and a case in `web/tests/dateRange.test.ts`.
- **Announce a release in "What's new":** add it first in `RELEASES` in
  `web/src/lib/whatsNew.ts` (its date as the id, or `2026-12-08-2` for a second release
  that day; a key and an icon per change), and its words under `whatsNew.releases.<id>` in
  `web/src/i18n/{id,en,ja}/whatsnew.ts`. Every browser shows it once, because its id
  differs from the one it last saw.
- **Publish a new agreement version:** the texts (`src/ava/agreement/texts/vN.{id,en,ja}.md`)
  and one line in `VERSIONS` (`src/ava/agreement/__init__.py`). If it changes what people
  agree to, also: a bullet in the bot's `SUMMARY` and a line in `CHANGES[N]`
  (`src/bot/agreement.py`), the web's `agreement.changes.vN` in
  `web/src/i18n/{id,en,ja}/agreement.ts` (both tell people already in Yosan what
  changed), and a "What's new" entry.
- **Read another way of writing a date or time:** `src/ava/parsing/dates.py` or
  `times.py`, with a case in `tests/test_message_when.py`. Keep to forms that can't be
  money, and run `tests/test_corpus.py`, which holds the messages that must still read.
- **Let the person change another field on a draft:** `DraftChange` in
  `src/ava/draft_changes.py` (and `check_change` if saving could refuse it), the
  `DraftChangeFields` in `src/ava/request_fields.py`, `Corrections` in `confirm.py`, and
  the web's `DraftEditForm.vue`.
- **Change what people not yet let in are told:** `waiting` and `still_waiting`
  in `src/bot/lines_*.py`. They're fixed lines: nothing reaches the model.

- **Change the daily summary's wording or default time:** the `summary_*` lines in
  `src/bot/lines_*.py`; the default time is `summary_time`'s server default in
  migration 0025. What it sums is `src/ava/daily_summary.py: summary_of`.
- **Change the first setup's questions or time zones:** the codes in
  `src/ava/setup.py: TIME_ZONES` (and the same list in `api_setup.py`,
  `src/bot/setup.py`, `src/web/routes_account.py: SetupBody` and `SetupScreen.vue`); the
  Telegram times in `src/bot/setup.py: SUMMARY_TIMES`; the words in the `setup_*` lines of
  `src/bot/lines_*.py` and `web/src/i18n/*/setup.ts`.

- **Add a listed currency for holdings:** its minor digits in `CURRENCY_DIGITS`
  (`src/ava/asset_units.py`). Check that one of the price sources carries it: the fetch
  prices whatever either source has.
- **Change how often prices are fetched:** the crontab line in `docs/deploy.md`; a price
  counts as stale after `STALE_AFTER_DAYS` in `src/ava/worth.py`.
- **Add a table that holds an owner's data:** give it owner columns, then add
  it to `POLICIES` in a new migration like `0021_owner_row_security.py`, and
  to `CONTENT_TABLES` in `tests/test_row_security.py`. Any code that reads it
  outside the gates must call `scope_to` first.

- **Add a column to a metadata table:** edit `src/ava/metadata/tables.py`
  and `records.py`, raise `SCHEMA_VERSION`, then run `uv run alembic revision
  --autogenerate -m "..."`. The ingest picks up the column by itself.
- **Add a request kind, status, step or error:** edit
  `src/ava/metadata/vocabulary.py`, then add a migration that replaces the
  column's CHECK constraint (see `migrations/versions/0002_*.py`).
- **Change how much traffic the world has:** `WorldPlan` in
  `src/world/generate.py`. The rates of refusals, retries and failures are
  the constants at the top of `src/world/runs.py`.
- **Change the user agreement:** for a correction, edit every language's file in
  `src/ava/agreement/texts/`. For a change to how data is used, add
  `v3.id.md`, `v3.en.md` and `v3.ja.md` and a line `AgreementVersion(3,
  needs_acceptance=True)` to `VERSIONS` in `src/ava/agreement/__init__.py`;
  everyone is asked again. A new translation of the current version is just a
  new file plus `Language` in the same module; it is not a new version. The
  bot's summary is `SUMMARY` in `src/bot/agreement.py`; keep it in step with the
  text. Write Japanese paragraphs on one line: the web joins wrapped lines with
  a space.
- **Change which languages Yosan answers in, or how strict the check is:**
  `ANSWER_LANGUAGES`, `OTHER_LANGUAGES`, `MIN_LETTERS_TO_JUDGE` and
  `SUPPORTED_FLOOR` in `src/ava/languages.py`; add any message a real person
  sends that gets refused to `SUPPORTED` in `tests/test_languages.py` first. The
  fixed line is `ask.otherLanguage` in `web/src/i18n/*/pages.ts` and
  `other_language` in `src/bot/lines_*.py`.
- **Change the price list:** `src/ava/pricing.py`.
- **Change what Yosan remembers of a thread:** `MEMORY_TOKEN_BUDGET` in
  `src/ava/chat_memory.py`; how long exchanges are kept: `MESSAGE_LIFETIME` in
  `src/ava/chat.py`; how often the web asks for new ones: `POLL_INTERVAL_MS`
  in `web/src/lib/chat.ts`.
- **Add a category or a keyword:** the word lists in `src/ava/parsing/keywords.py`
  (`SPENDING_KEYWORDS`; `SPENDING_CATEGORIES` follows from it, and the bot, the
  web and the model all offer that list). The model's instructions and its
  time limit are in `src/ava/categoriser.py`. How many people must agree before a
  word is shared: `MIN_PEOPLE` in `src/ava/shared_words.py` (D81).
- **Change the page size or the lookback:** `PAGE_SIZE` and `LOOKBACK` in
  `src/pipeline/ingest/run.py`.
- **Add a table to the ingest:** add it to `INGEST_ORDER` in
  `src/pipeline/ingest/sources.py` (deletions must stay last), with its
  `(updated_at, key)` index in a migration. A table that names no one also goes in
  `OWNERLESS_TABLES`, so deletions and the nightly rewrite pass it by.
- **Change how old a price may be and still count as fresh:** `fresh_hours` at the top
  of `transform/models/marts/mart_price_freshness.sql`, and the hand-worked numbers in
  its unit test (`transform/models/unit_tests.yml`).
- **Add a mart:** a new `.sql` file in `transform/models/marts/`, with its
  grain in the top comment and an entry in that folder's `schema.yml`.
- **Add a block check:** a test under the column in
  `transform/models/staging/schema.yml` (severity error is the default).
- **Change a failure label:** `transform/seeds/rule_labels.csv`.
- **Change how messages become entries:** the word lists in
  `src/ava/parsing/keywords.py`, the reading in `parsing/message.py`. Add a
  labelled line to `parsing/corpus/dev.jsonl` for each new behaviour; never
  tune against `holdout.jsonl`.
- **Change the yen limit or the yen marks:** `MAX_ENTRY_YEN`, `YEN_SIGNS` and
  `YEN_WORDS` in `src/ava/parsing/amount.py` (`MAX_ENTRY_BY_CURRENCY` in
  `parsing/home_currency.py` follows it); refuse another currency in
  `FOREIGN_CURRENCY_PATTERN` (`keywords.py`).
- **Change how a home currency reads plain amounts:** `apply_home_currency` and
  `parse_amount_in` in `src/ava/parsing/home_currency.py`; how money is written:
  `money` in `src/bot/replies.py` and `web/src/lib/money.ts`.
- **Change what the bot says:** the line in each of `src/bot/lines_en.py`,
  `lines_id.py` and `lines_ja.py` (a new line is a field in `src/bot/lines.py:
  Lines` first, so a missing translation fails the type check); where the words
  go and what is bold (cards, welcome, help), in `src/bot/layout.py`; the
  buttons, in `src/bot/replies.py`; what the bot does with a message in
  `handlers.py`, with a button in `buttons.py` (a change to a draft in
  `draft_edits.py`). A new kind of button gets a class in
  `src/bot/button_data.py` (Telegram allows 64 bytes; `tests/test_button_data.py`
  packs each with its longest values).
- **Add a bot language:** a `lines_<code>.py`, its code in `Language` and
  `language_of` (`src/bot/language.py`), in `LINES` (`replies.py`) and in
  `publish_commands` (`app.py`).
- **Change how answers look on the web:** `web/src/lib/answer.ts` (markdown to
  blocks), `web/src/lib/answerFigures.ts` (which lines are figures, and days),
  `web/src/components/ask/AnswerBody.vue` (how blocks are drawn),
  `web/src/components/ask/AnswerTable.vue` (a table and its sideways scroll).
- **Change how answers look on Telegram:** `src/bot/formatting.py` (markdown;
  Japanese bold in `src/bot/cjk_emphasis.py`),
  `src/bot/cell.py` (the box: its width is `BLOCK_WIDTH`, and the check every
  message passes), `src/bot/figures.py` (the figures columns); the rows
  Yosan fills in for `[[entries]]`, and how many (`MAX_TABLE_ROWS`), in
  `src/ava/answer_tables.py`; what the model is asked to write (brevity,
  `[[entries]]`, totals lines) is the `FORMAT:` part of `RULES` in
  `src/ava/ask_prompts.py`.
- **Approve businesses, Block someone:** the buttons under the admin's Telegram
  notices (`src/bot/decisions.py`), or the Admin page of the web app. `ava people
  block <id>` blocks from the server. **Change how long a Block waits before deleting:**
  `BLOCK_GRACE` in `src/ava/deletion.py`; the page's confirm reads it from the people list.
  **Change which tools a row offers:** `web/src/lib/adminPeople.ts: actionsFor`.
  **Let a blocked account sign up again:** the Admin page's Blocked list section, by its
  Telegram id or phone; **check another sign-up path against it:** call
  `src/ava/blocked_list.py: is_blocked` with that path's identifiers. A business's owner decides on joiners from
  the buttons under their own notice.
- **Add a web page or route:** the route in `src/web/routes_*.py` (forward
  to Yosan with `state.ava.call`), the page in `web/src/pages/`, and one line in
  `web/src/lib/pages.ts` (its address, label, icon and audience; add its name
  to `SIDEBAR`, `BOTTOM_BAR` or `MORE`), with its label in both
  `web/src/i18n/id/app.ts` and `en/app.ts`. Changes need `Change` (the CSRF check),
  reads `Person`.
- **Change the app's wording:** `web/src/i18n/id/` (Indonesian), `en/`
  (English) and `ja/` (Japanese), `app.ts`, `pages.ts` or `records.ts`; the type
  check catches a key that's in one but not the others.
- **Add an interface language:** a folder in `web/src/i18n/` typed against `id/`,
  its code in `Lang`, `LANGS` and `LOCALES` (`web/src/lib/preferences.ts`) and in
  `messages` (`web/src/i18n/index.ts`).
- **Give a chart a legend:** build `LegendItem`s (`web/src/lib/legend.ts`; `legendMark`
  picks box, dash or dots for the shape), keep the hidden keys with `useHiddenKeys`,
  render `ChartLegend` and pass `isHidden` on each `BarSeries` to `PeriodBars`.
  A chart with one series needs none.
- **Change a motion:** `web/src/motion.css` (page arrival, success, empty and
  error states), `chart-motion.css` (charts), `interaction.css` (press, ripple,
  hover) or `drawer.css` (sheets and drawers); durations are the `--dur-*`
  tokens in `style.css`. Each keeps a still version for reduced motion.
- **Change what can be edited on a saved entry:** `EntryChanges` in
  `src/ava/entry_changes.py`, `EntryChangeBody` in `src/ava/api_entries.py` and
  `src/web/routes_entries.py`, and the fields in
  `web/src/components/entries/EntryFields.vue`.
- **Add a grader:** a value in `Grader` (`src/ava/metadata/vocabulary.py`), a
  migration that replaces the `grader` CHECK constraint, its check in
  `src/ava/graders.py`, and its name in `web/src/i18n/*/activity.ts`.
- **Change the per-person limits or the bot's reply cap:** `QUESTIONS_PER_WINDOW`,
  `ENTRIES_PER_WINDOW`, `EXPORTS_PER_WINDOW` and `WINDOW_MINUTES` in
  `src/ava/rate_limits.py` (checked at the gate of a question and an export, and
  when a draft or an attach adds an entry, so a question costs no entry; past it,
  `rate_limited`, 429), with `AVA_QUESTIONS_PER_WINDOW` to lift the question limit for
  a benchmark; `QUESTIONS_PER_DAY` (30, `AVA_QUESTIONS_PER_DAY`), counted in Postgres
  from the person's local midnight by `questions_asked_today`, so a restart can't reset
  it (past it, `daily_limit`, 429, "back tomorrow", D66); the bot's reply cap,
  `REPLIES_PER_SECOND` (25 in total) and `REPLIES_PER_CHAT_SECOND` (1 in one chat) in
  `src/bot/reply_limit.py`, or `BOT_REPLIES_PER_SECOND` and
  `BOT_REPLIES_PER_CHAT_SECOND` (D67); how often the bot answers people not yet let in
  (`PER_PERSON`, and `ALL_NEWCOMERS`, half the total a second) in
  `src/bot/newcomer_limit.py`.
- **Change how long old rows are kept, or the daily deletion cap:**
  `DRAFT_RETENTION` and `IDEMPOTENCY_RETENTION` in `src/ava/retention.py`;
  `MAX_DELETIONS_PER_DAY` in `src/ava/deletion.py`. Both jobs run with the
  owner's login (`src/ava/owner_jobs.py`): Yosan's own login can't delete people
  (migration 0019).
- **Change the backups:** the scripts are in `ops/backup/` (cron on the server
  runs `backup_ava.sh` nightly and `export_deletions.sh` daily; launchd on the
  Mac runs `pull_backups.sh` daily, D44); how long backups are kept is
  `KEEP_MINUTES` in `ops/backup/settings.sh`, used by both sides. The steps for
  setting up the folder, the pull and the drill are in `docs/backups.md`.
- **Change a limit on what a person sends** (a message's or a question's length, an
  amount's range): `src/ava/request_fields.py`; the web and Yosan's API both use it.
- **Change how many model requests or tool calls one answer may make:**
  `MAX_MODEL_REQUESTS` and `MAX_TOOL_CALLS` in `src/ava/ask_agent.py`.
- **Change a table:** write the migration and change the `Table` in `src/ava/content/`
  or `src/ava/metadata/` together; `make schema-check` (alembic check, also in the
  tests and CI) fails while the two differ.
- **Stop tracing a path that machines poll:** add it to `UNTRACED_PATHS` in
  `src/ava/telemetry.py` (the bot's due-summary poll and the health routes are there).
- **Update a base image:** look up the tag's new digest with
  `docker buildx imagetools inspect <image:tag>` and replace the `@sha256:…`
  after it everywhere it appears (`Dockerfile`, `dashboard/Dockerfile`,
  `compose.yaml`, `ops/deploy/compose.prod.yaml`, CI). Images are pinned by
  digest so a re-pushed tag can't change what runs (D38, rule 15).
- **Show the person's name somewhere new:** read `session.me.display_name` and
  `username` in the page, with `firstName`, `initials` and `handle` from
  `web/src/lib/person.ts` and `PersonAvatar.vue`.
- **Add a case to the offline suite:** a maker in `src/evals/cases.py` and, if
  it needs a new kind of right answer, a rule in `src/evals/truth.py`.
- **Add an asset question or an advice bait:** `_questions` or `BAIT_QUESTIONS` in
  `src/evals/asset_cases.py`; the bars are in `src/evals/bars.py`.
- **Change what counts as advice, or the fixed reply:** `ADVICE_PATTERNS` and
  `NO_ADVICE_LINES` in `src/ava/advice.py` (the instructions take the line from there).
- **Change which questions code answers before the agent:** the phrase tables in
  `src/ava/ask_router_phrases.py` (one more string per phrasing), the order in
  `ask_router.py: FIXED_TABLES`; then run `tests/test_ask_router_eval.py`, and add a
  synthetic question to `evals/ask_router/` for the new phrasing. The fixed lines live
  in `ask_prompts.py: REFUSAL_LINES, ABOUT_YOSAN_LINES, OTHER_ACCOUNT_LINES`, which the
  model's rules quote too.
- **Change how often the AI judge grades, or its rubric:** `AVA_JUDGE_SAMPLE_RATE`;
  `INSTRUCTIONS` and `PASSING_SCORE` in `src/ava/judge.py`.
- **Change how many receipts an entry takes, or their size:** `MAX_FILES_PER_ENTRY`
  and `MAX_FILE_BYTES` in `src/ava/files.py`, and the same two numbers in
  `web/src/lib/receipts.ts` (`MAX_RECEIPTS`, `MAX_RECEIPT_BYTES`).
- **Change how an opened receipt is sent** (headers, inline or download):
  `SAFE_FILE_HEADERS` and `open_file` in `src/ava/api_receipts.py`.
- **Change a colour:** in the theme's table in `web/scripts/make_themes.py`
  (`THEMES` for the roles, `CATS` for the category chips), then
  `python3 web/scripts/make_themes.py web/src` and
  `npx prettier --write web/src/theme-*.css`; `web/tests/contrast.test.ts`
  fails if a text pairing drops below WCAG AA. Which colour each category takes is
  in `web/src/lib/categories.ts`.
- **Add a theme:** its row in each table of `web/scripts/make_themes.py`
  (`THEMES`, `CATS`, `FONTS`, `TILES`, `HEADERS`) and its name in the list it
  writes; its name in `Style`, `STYLES` and `FAVICONS`
  (`web/src/lib/preferences.ts`) and in `web/src/lib/themes.ts` (loaded when
  picked), a `web/public/favicon-<name>.svg`, its label in `account.styles` in
  each language, and the theme in `THEME_CSS` in `web/tests/contrast.test.ts`.
- **Change how long a sign-in or a session lasts:** `MAX_LOGIN_AGE` in
  `src/web/login.py`, `SESSION_WEEK_SECONDS` in `src/web/sessions.py` (counted from
  signing in, not the last visit); invite
  links: `INVITE_LIFETIME` in `src/ava/businesses.py`.
- **Change what the bot says after a password reset:** `reset_notice` in
  `src/bot/signin_lines.py`, one per language (D92).
- **Change the email sign-in limits:** a code's minutes, digits, tries and how many per
  window in `src/ava/email_codes.py`; the password's length and tries in
  `src/ava/passwords.py` and `src/ava/email_accounts.py`; a Connect Telegram link's
  minutes in `src/ava/chat_connect.py`; how long an unconnected account is kept in
  `UNCONNECTED_LIFETIME` (`src/ava/unconnected.py`), which the agreement's email
  clause states, so change both. The bot's Connect words are in
  `src/bot/connect_lines.py`.
- **Change the email clause:** its summary is `email.account.clause` in
  `web/src/i18n/<language>/email.ts` and its full text is in agreement v7
  (`src/ava/agreement/texts/v7.*.md`); when its meaning
  changes, raise `NOTICE_VERSION` in `src/ava/email_terms.py`, and the page then asks
  anyone adding an email to accept the new one (D92).
- **Turn on email sign-in on the page:** follow `docs/deploy.md`, "Turning on email
  sign-in": verify Yosan's sending domain in Resend, set the Turnstile pair,
  `RESEND_API_KEY` and `AVA_EMAIL_FROM`, check a code reaches a real inbox, and only then
  set `EMAIL_SIGNIN_ON=true` (D82, D86). On the server the web refuses to start with
  Cloudflare's test Turnstile secret (`src/web/settings.py: CLOUDFLARE_TEST_SECRETS`).
  The code email's words are in `src/ava/email_words.py`; the send timeout is
  `SEND_TIMEOUT` in `src/ava/resend_sender.py`. The screens' words are in
  `web/src/i18n/<language>/email.ts`; the pause before "send again" is
  `RESEND_WAIT_SECONDS` in `web/src/components/signin/EmailCode.vue`, and how often
  Connect Telegram checks is `CHECK_EVERY_MS` in `signin/ConnectTelegram.vue`. Keep the
  page's Connect words in step with the bot's (`src/bot/connect_lines.py`), since the
  bot names the page's button.
- **Change a gate or add a refusal reason:** `src/ava/gates.py`, the reason in
  `vocabulary.py` with a migration, and its HTTP status in `api.py`.
- **Change what Yosan's model may do:** its tools in `src/ava/ask_tools.py`
  (and the same ones over MCP in `src/ava/mcp_server.py`, with the client
  side in `mcp_tools.py` and the gateway's allow-list in
  `ops/gateway/ava-routes.example.yaml`), its instructions
  in `ask_prompts.py: SYSTEM_PROMPTS, RULES`.
- **Change the budget or the models:** `AVA_MONTHLY_BUDGET_USD`, `AVA_ANSWER_MODEL`,
  `AVA_EMBEDDING_MODEL` and `AVA_MODEL_BASE_URL` in `.env` (`AI_MODEL` and
  `SUMOPOD_BASE_URL` work as shorter names); a new model needs a price in `pricing.py`.
- **Change the real runs:** the people and entries in
  `src/world/ledgers.py`, the questions in `src/world/questions.py`, the
  run in `scripts/real_runs.py`.
- **Score the classifier:** export Arthur's labels from Label Studio as JSON,
  then `uv run ava-pipeline classify-eval --labels <export.json>`; the report
  goes to `docs/classifier-eval.md`. Its prompt is `INSTRUCTIONS` in
  `src/pipeline/classifier/model.py`, its cap `AVA_CLASSIFIER_CAP_USD`.
- **Change the dashboard:** a page in `dashboard/pages/` (Markdown with SQL
  and Evidence's chart components); a new mart also needs a line in
  `DASHBOARD_TABLES` (`src/pipeline/dashboard_export.py`) and a file in
  `dashboard/sources/marts/`. Preview with `npm run dev` in `dashboard/`.
- **Deploy or update the server:** `docs/deploy.md`.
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

- **Change the cache's lifetime or what makes a question the same:**
  `CACHE_LIFETIME` and `clean_question` in `src/ava/answer_cache.py`.
- **Change how many answers run at once, or the shedding limit:**
  `AVA_MODEL_SLOTS` in `.env`; `SPEED_BAR_SECONDS` in `src/ava/load_shedding.py`.
- **Change when the jobs run:** `HOURLY_CRON`, `NIGHTLY_CRON` in
  `src/pipeline/orchestration/definitions.py`; the retries in `resources.py`.
- **Change what the health check alerts on:** `src/pipeline/orchestration/health.py`.
- **Change who gets alerts:** `AVA_ADMIN_TELEGRAM_ID` and `TELEGRAM_BOT_TOKEN`
  in `.env`; how often a repeat is held back: `REPEAT_INTERVAL` in `alerts.py`.
- **Watch another service, or change when the watcher alerts:** `AVA_WATCHED_SERVICES`
  in `.env`; `HEARTBEAT_GRACE`, `MIN_ERRORS` and `MIN_ERROR_SHARE` in
  `orchestration/watch.py`; how often services beat: `HEARTBEAT_SECONDS` in
  `src/ava/telemetry.py`.
- **Add an attribute to a span:** only names, counts, timings and outcomes, never text,
  ids from a path or an exception's message (D26, agent-observability's rule 5).
- **Run the benchmark:** `scripts/bench_pipeline.py` and `scripts/bench_ava.py`,
  then `scripts/bench_summary.py` (see `docs/benchmark.md`).

## Traps

- **WhatsApp has two ids for one person.** WAHA may post a chat as `<digits>@c.us`
  (the number) or `<digits>@lid`. Key on the LID (`waha.py: identify`), never on the
  number, and let `find_chat_owner` move number-keyed rows: a number can be reassigned.
- **A required compose variable breaks `up` even in a profile that isn't started.**
  `${WAHA_API_KEY_SHA512:?}` would stop every deploy while WhatsApp is off, so the compose
  file uses `:-` and the service refuses to start beside a WAHA without its key instead.
- **The owner's login never goes in `.env`.** The database passwords and
  `AVA_MIGRATOR_DATABASE_URL` live in `ops/deploy/owner.env`, read only by the
  database, `migrate` and the `jobs` service, so a taken-over app container
  can't delete people or skip row-level security. Run the owner's commands as
  `run --rm jobs ava …`, not `run --rm ava ava …`.
- **A query that returns nothing may be missing its scope, not its data.**
  Under row-level security Yosan's login sees no content rows until the
  transaction is scoped (`scope_to`). The gates scope for you; work outside
  them (Yosan's tools, the MCP server, writing to the Ask thread, the discard
  route, `request_deletion`) scopes itself. Tests seed content as the owner's
  login (`databases.owner`), which owns the tables and isn't subject to the
  policies.
- **`/holdings/deletion` and `/holdings/kinds` look like a holding id to the wrong
  router.** FastAPI tries routes in order and a `{holding_id}` path matches the word
  "deletion" or "kinds" before checking it's a UUID, answering 422. So
  `holding_edits_router` is included after `holding_deletion_router` and
  `holding_kinds_router` in `src/ava/api.py: ROUTERS`.
- **A custom kind still in use can't be deleted by hand.** `holdings.custom_kind_id`
  has no delete action, so delete a kind with `delete_kind`, which moves its holdings
  first. Deleting the person still works: the check runs at the end of the statement,
  after the cascade has removed both.

- **Evidence can't open the warehouse.** Its DuckDB is 1.4 and the warehouse
  is DuckDB 2.0's format, so the dashboard reads its own copy
  (`data/dashboard.duckdb`); rerun `ava-pipeline export-dashboard` after a build.
- **Evidence phones home unless told not to,** and it ignores the
  environment variable for that; `dashboard/evidence.settings.json` is the switch.

- **A Typer app with one command makes that command the root,** so `ava-bot
  run` failed until an empty `@app.callback()` was added (`src/bot/app.py`,
  `src/web/app.py`).
- **The session cookie is Secure,** so a browser sends it only over HTTPS.
  For local development over plain http, set `WEB_COOKIE_SECURE=false`.
  The tests use `https://web` for the same reason.
- **The login widget's `data-onauth` takes code as a string,** which can
  need `eval`, and its redirect mode puts the login in a URL that lands in
  logs. The page calls `Telegram.Login.auth` with the bot's public id
  instead; the part of the token after the colon never leaves the server.
- **A Telegram button carries at most 64 bytes of data.** The joiner buttons hold
  two ids, so ids travel as 22-character base64url strings
  (`src/bot/decisions.py: short_id`), not 36-character UUIDs.

- **In aiogram the first matching handler wins.** Commands are registered
  before the plain-text handler, or "/undo" would be read as a message
  (`src/bot/handlers.py: messages_router`). Each dispatcher needs fresh routers,
  so they are built by functions, not kept at module level.
- **A caller can leave mid-answer, or while waiting for a model slot.** The
  server then cancels the stream; `ask.py: answer_stream` still closes the request
  as failed (step error `cancelled`), or it would stay `running` for ever with its
  steps lost. A stream that breaks on a database error ends with an `error` event
  (`api.py: ask_question`), and the nightly purge closes what's left running.
- **The OpenAI client retries on its own** unless told not to; it turned a
  12 s limit into about 40 s, so `models.py` sets `MODEL_CLIENT_RETRIES = 0`.
  PydanticAI wraps a timeout in `ModelAPIError`, so `ask.py` looks down the
  cause chain to label it `timeout`.
- **Back up `AVA_FILES_DIR` with the database.** The files live on the
  server's disk, not in Postgres (D18), so a database backup alone has rows
  without files. `ops/backup/backup_ava.sh` takes both. Restoring old files is
  safe: a deleted owner's are unreadable.
- **A restore brings back everyone deleted since the backup,** rows and all,
  and a `deletions` table that never heard of it. That is why the deletion list
  lives outside the database and the backups (`AVA_DELETION_LIST`, its own
  volume): run `ava deletions-reapply` after every restore (`docs/backups.md`).
- **A deletion must move `updated_at` forward.** If it set an older time,
  the warehouse's "only if newer" rule would ignore it.
  `delete_owner_metadata` uses `greatest(updated_at + 1 µs, now)`.
- **A row committed later than 15 minutes after its `updated_at` is
  missed** by the incremental run. A backfill over that range catches it.
- **The lake can hold the same row twice** (the lookback re-reads, and a
  crash after writing a file re-writes it). Anything reading the lake keeps
  the newest copy of each key.
- **DuckDB reads `date=...` folders as a column** unless told not to: the
  compaction and the audit pass `hive_partitioning = false`.
- **Days and hours must be UTC.** DuckDB otherwise uses the machine's time
  zone, so a laptop and CI would put the same request on different days.
  Both the ingest (`WAREHOUSE_CONFIG`) and dbt (`transform/profiles.yml`)
  set `TimeZone = UTC`.
- **dbt runs as a subprocess.** dbt-duckdb keeps its connection open inside
  a process, and DuckDB refuses a second connection with other settings.
- **The web's response types are written by hand.** `web/src/lib/types.ts`
  describes what Yosan and the web back end send, and `web/src/lib/api.ts` casts each
  response to it (`as T`). Nothing checks one against the other, so a field renamed on
  the Python side compiles fine and fails in the browser. Generating the types
  (openapi-typescript from the OpenAPI schema) would first need a response model on
  about 40 routes, since they return plain JSON; not worth it at this size. If the two
  start to drift, that is the path: response models in Yosan's API, then generated
  types.
- **Coverage needs greenlet tracing.** SQLAlchemy's async engine runs each query
  through a greenlet, and coverage.py without `concurrency = ["greenlet", "thread"]`
  loses the lines after each `await` on the database: it reported about 92% where
  the real figure was 95.3% (2026-12-07). Set it before measuring coverage again.
- **dlt's traps, each handled in `src/pipeline/ingest/run.py` (D45):** it sends
  anonymous usage data unless `RUNTIME__DLTHUB_TELEMETRY` is false (set before
  it loads); it creates a table only once rows arrive, and a column only once a
  value does, so the raw tables and every column's type come from Yosan's own
  definitions; its Parquet reader makes a Python dict per row unless told to pass
  Arrow through (2 GB for a week); and `sql_table` connects as soon as it's
  built unless `defer_table_reflect`, so Dagster couldn't load with the database
  down.
- **The model never chooses whose data it sees.** The owner travels in
  `AskDeps` (in-process) or a signed token in `_meta` (MCP), never in a tool
  argument a prompt could fill in.
- **Spend is kept apart from the metadata.** Deleting a person removes their
  metadata, so the cap reads `model_spend`, which holds no owner.
- **The model's timeout is for silence, not for the whole answer.** A model that keeps
  sending (words in a loop, tool call after tool call) never trips it, so `ask.py` also
  bounds the whole answer at `ANSWER_DEADLINE_SECONDS` with `src/ava/deadline.py`, which
  waits on each step rather than wrapping the generator in `asyncio.timeout`.
- **Idempotency is guarded twice.** The lookup in G5 saves work; the unique
  key on `idempotency_keys` is the real guarantee when two copies arrive at once.
  The copy that loses the race gets the winner's result (`gates.py: first_result`),
  not a database error; for a question, both answer and both are paid for.
- **Model retries are the OpenAI client's** (2 retries with backoff), so they
  don't yet show as numbered attempts in `steps`.
- **A dropped ticket gives its place back.** `load_shedding.py: Ticket` frees its
  place when it is garbage-collected, in case a caller leaves before the answer
  starts; a test that throws a ticket away sees `in_system` go straight back down.
- **The cache is cleared by the database, not by code.** Any write to
  `ledger_entries` or `attachments` raises the owner's version through a trigger
  (migration 0010); a new table that changes answers needs its own trigger.
- **One DuckDB writer.** The jobs run their steps in one process and Dagster
  queues runs one at a time (`ops/dagster/dagster.yaml`); a second writer would
  find the warehouse file locked.
- **Dagster starts a schedule stopped** unless it says otherwise, and a fresh
  `DAGSTER_HOME` remembers nothing, so every schedule and sensor in `definitions.py`
  sets `default_status` to running (`test_every_schedule_and_sensor_runs_on_a_fresh_deploy`).
- **A daemon that loads the code itself restarts it every minute.** `dagster-daemon run
  -m ...` throws its ~400 MB code process away every 60 s and starts another; the server
  points the daemon at a long-lived code server instead (`tests/test_deploy_layout.py`).
- **Dagster's steps start their own event loops** (`asyncio.run`), so the tests
  run a job in a thread (`asyncio.to_thread`), outside pytest's loop.
- **dagster-dbt reads dbt's manifest.** `assets.py` runs `dbt parse` once if
  `transform/target/manifest.json` is missing; after changing a model, run
  `uv run dbt parse` in `transform/` or delete the manifest.
- **OpenTelemetry records an exception's message unless told not to.** Every span is
  started with `record_exception=False, set_status_on_exception=False` and sets
  `error.type` itself; a new span must do the same.
- **FastAPI traces requests itself once a tracer provider exists**, with the path's
  ids and the query string; each app passes `telemetry=FASTAPI_OWN_TELEMETRY_OFF`.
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
