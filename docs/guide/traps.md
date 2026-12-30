# Traps

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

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
  `holding_kinds_router` in `src/ava/api/app.py: ROUTERS`.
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
  server then cancels the stream; `ava/ask/answer.py: answer_stream` still closes the request
  as failed (step error `cancelled`), or it would stay `running` for ever with its
  steps lost. A stream that breaks on a database error ends with an `error` event
  (`ava/api/app.py: ask_question`), and the nightly purge closes what's left running.
- **A stream closed between two words must end the model run in the same task** (bug 82).
  PydanticAI's stream holds an anyio cancel scope entered in the caller's task. If the
  answer's inner generators are left suspended, asyncio closes them later in a task of
  its own, which exits that scope there and cancels the caller. So each generator closes
  the one inside it (`contextlib.aclosing`), and `src/ava/ask/model_run.py: stop_run`
  cancels the run with PydanticAI's `CancellationToken` before leaving its context.
  `tests/ava/ask/test_ask_failures.py` forces a garbage collection after the close to catch it.
  A stream dropped without any close is closed by asyncio's clean-up in its own task, so
  `stop_run` only cancels and leaves the run in the task that opened it (bug 83), and the
  API's loops (`ava/api/app.py: json_lines`, `ava/api/chat.py: kept_answer`) always close
  what they read themselves.
- **The OpenAI client retries on its own** unless told not to; it turned a
  12 s limit into about 40 s, so `models.py` sets `MODEL_CLIENT_RETRIES = 0`.
  PydanticAI wraps a timeout in `ModelAPIError`, so `ava/ask/answer.py` looks down the
  cause chain to label it `timeout`.
- **Back up `AVA_FILES_DIR` with the database.** The files live on the
  server's disk, not in Postgres (D18), so a database backup alone has rows
  without files. `ops/backup/backup_ava.sh` takes both. Restoring old files is
  safe: a deleted owner's are unreadable.
- **A restore brings back everyone deleted since the backup,** rows and all,
  and a `deletions` table that never heard of it. That is why the deletion list
  lives outside the database and the backups (`AVA_DELETION_LIST`, its own
  volume): run `ava deletions-reapply` after every restore (`docs/backups.md`).
- **A restore also forgets every Undo since the backup,** so the request it undid waits again,
  often due that night. `ava deletions-reapply --yes` gives each 3 days more
  (`src/ava/deletion/after_restore.py`).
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
  sending (words in a loop, tool call after tool call) never trips it, so `ava/ask/answer.py` also
  bounds the whole answer at `ANSWER_DEADLINE_SECONDS` with `src/ava/ask/deadline.py`, which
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
  points the daemon at a long-lived code server instead (`tests/ops/test_deploy_layout.py`).
- **Dagster's steps start their own event loops** (`asyncio.run`), so the tests
  run a job in a thread (`asyncio.to_thread`), outside pytest's loop.
- **dagster-dbt reads dbt's manifest.** `assets.py` runs `dbt parse` once if
  `transform/target/manifest.json` is missing; after changing a model, run
  `uv run dbt parse` in `transform/` or delete the manifest.
- **The tests run in parallel** (`pytest -n`, pytest-xdist): one process per CPU, each
  with its own template database and copies of it. A test may not write anywhere another
  process writes: use `tmp_path`, never a fixed path or port. A test that runs dbt takes
  `dbt_writes_to_worker_folder` (`tests/conftest.py`), since `transform/target` is one
  folder for everyone; Dagster's import-time `dbt parse` runs once, in pytest's main
  process, before the workers start.
- **OpenTelemetry records an exception's message unless told not to.** Every span is
  started with `record_exception=False, set_status_on_exception=False` and sets
  `error.type` itself; a new span must do the same.
- **A provider's error body can quote the question.** A failed model call keeps only its
  HTTP status and the provider's short error code (`insufficient_quota`), on the generate
  or judge span and in one `model_call_failed` log line
  (`src/ava/request/provider_failure.py`, `recording.py: failed_model_step`). Never log
  the body or the exception's message.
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
