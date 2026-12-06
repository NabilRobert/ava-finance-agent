# Phase 4: Design

**Status (2026-12-04):** written with Arthur piece by piece. Requirement
numbers point to phase 2, decisions to phase 5.

**Since then:** Ava stands alone (D19) and replaces the frozen tracker (D38).
Where this design says "Project 9" calls Ava or holds the caller key, read
Ava's own bot and web back end; nothing reads or writes the tracker.

## The whole system

```mermaid
flowchart LR
    tg[Telegram] --> p9[Project 9 tracker]
    p9 -- "request + caller key + idempotency key" --> ava[Ava service]
    ava --> model[Local model, Ollama]
    ava --> content[(Content tables: photos, help index, cache)]
    ava --> meta[(Metadata tables: requests, steps, feedback, deletions)]
    gen[Generator, synthetic volume] --> meta
    meta -- "read-only role, metadata only" --> ingest[Ingest, hourly]
    ingest --> wh[(Warehouse)]
    wh --> dbt[dbt marts]
    dbt --> dash[Dashboard]
    dbt --> clf[Failure classifier]
    ava -. traces .-> jaeger[Jaeger, agent-observability]
    ingest -. traces .-> jaeger
    dash -. "link by trace id" .-> jaeger
    op[Operator, via MCP-backbone] -- "read-only metadata role" --> meta
```

## 1. The data model

Ava's Postgres is split in two, and the database enforces the split.

| Content tables (never leave Ava) | Metadata tables (the pipeline may read) |
|---|---|
| `attachments` (encrypted photo, document type) | `requests`: request id, user id, business id, kind, document type, status, refusal reason, times, trace id, `updated_at` |
| `index_chunks` (the help index) | `steps`: request id, attempt, step kind, status, error type, latency, tokens, model, estimated cost |
| `entry_links` (attachment to entry) | `feedback`: request id, thumbs up or down |
| | `deletions`: owner id, when |

- The pipeline logs in with a role that can only `SELECT` the metadata
  tables. A pipeline bug can't read a receipt (N4).
- **Late updates:** rows are picked by `updated_at`, not start time, so a
  request that finishes after the last run is picked up next time. Every
  run re-reads the last 15 minutes, to catch rows committed a moment late
  with a slightly older `updated_at`. The upsert on `request_id` makes the
  re-read harmless (P1).
- **Deletes:** a deleted row leaves nothing to notice, so Ava writes each
  deletion to `deletions`, and the pipeline deletes its own copy from it
  (A8, N8).

### Validation on both sides

Project 9 checks a request before sending it, and Ava writes only after
its own checks pass (Arthur, 2026-12-03). Ava re-runs every gate (G1–G5)
even when Project 9 already checked: the client's check saves a wasted
round trip, and only the server's check is a security boundary. Both
sides use one schema, published by Ava from its Pydantic models, so the
two checks can't drift apart.

### One writer per table

Each side writes only its own data (Arthur, 2026-12-03). Project 9 reads
Ava's results through Ava's API; only Ava writes and updates Ava's
tables. Ava reads Project 9's entries through a read-only role scoped to
one owner per call, and never writes them.

## 2. Ava's request path

Each step below is a span and a row in `steps`.

```mermaid
flowchart TD
    subgraph attach [Attach: no model, milliseconds]
        a1[Gate G1-G5] --> a2{Allowed type, under 10 MB?}
        a2 -- no --> a3[Refuse]
        a2 -- image --> a4[Shrink to WebP] --> a5[Encrypt with the owner's key]
        a2 -- PDF --> a5
        a5 --> a6[Store, link to the entry, with document type]
        a6 --> a7[Reply 'attached' with the request id]
    end
    subgraph ask [Ask: live, streamed]
        q1[Gate G1-G5] --> q2[Prompt for the context]
        q2 --> q3[Router picks sources] --> q4[Fetch, filtered by owner]
        q4 --> q5[Model streams the answer] --> q6[Citations and grounding check]
        q6 --> q8[Photos of the cited entries] --> q7[Thumbs up or down later]
    end
```

- **Attach is quick.** In v1 Ava only stores the photo (Arthur,
  2026-12-04): no model, no OCR, so no queue is needed. Reading the text,
  masking and the mismatch flag come in v2.
- **File types and size** (Arthur, 2026-12-03 and 12-04): images (JPEG,
  PNG, WebP, HEIC) and PDFs. The type is judged from the file's first
  bytes, not its name. Anything over 10 MB, or of another type, is
  refused with a reason code (Telegram's bot download limit is 20 MB).
  - Images are shrunk to 1600 px on the longest side as WebP, about
    200–400 KB, still sharp enough to read in v2, then encrypted.
  - PDFs are stored as sent, encrypted. Ava never opens or renders one in
    v1, so a malicious PDF has nothing on Ava's side to attack; it only
    goes back to its owner.
- **Ask streams.** The reply appears word by word (the bot edits its
  message as the answer grows), so the first words show in a second or
  two even when the whole answer takes longer. The model is kept loaded
  between requests, because loading it cold costs several seconds.
- **Streaming versus the grounding check:** the check can only run once
  the answer is complete. An answer that fails it is edited to carry a
  visible warning, and the failure is recorded.
- **Retries:** model timeouts retry up to 2 times, waiting 1 s then 4 s.
  Each retry is a numbered attempt under the same request id.
- **Citations:** every answer lists the entries it used, and the photos
  attached to them come back with it, so the user can open the bill. An answer citing nothing, or something
  it didn't retrieve, is flagged as ungrounded.

### Retrieval and chunking

Text is cut by its structure, not into fixed-size pieces (Arthur,
2026-12-03).

| Index | How it's cut |
|---|---|
| Help | By heading, about 200–400 tokens, with the heading path in front |
| Entries | Not cut: they are rows, answered by the SQL tool |

- **Photos are found through their entry,** not by their content: the
  SQL tool finds the entries, and the photos linked to them come along.
- **Facts are filters, not search:** the context (personal or business)
  is a field on each help chunk and filters before the meaning search.
- **Two chunkers are built and compared** on the help index: plain
  500-token cuts versus cuts by heading, by recall at 5. The winner
  ships, and the table goes in the README.
- **v2, with photo reading:** an attachment index (one summary card per
  document plus line-item groups, keyword plus vector search, small
  chunks matched and the whole card returned).

### Tools over MCP

Two separate uses of MCP (Arthur, 2026-12-04):

| Who | Tools | Locked to |
|---|---|---|
| Ava's model, answering a user | `find_entries` (read-only SQL over entries), `list_photos` (photo ids of given entries), `search_help` | The owner who asked: the owner id travels in the call's `_meta` as a delegation token set by Ava, never chosen by the model |
| The operator, reading the logs | MCP-backbone's `list_tables`, `describe_table`, `sample_rows`, `run_query` | Ava's metadata tables, through the read-only metadata role |

- **mcp-gateway sits between Ava's model and its tools** (Arthur,
  2026-12-04): per-tool allow-list, a hash-chained audit line before each
  call, and every tool output scanned for prompt injection (an entry's
  name is user-typed text). It forwards `_meta` unchanged, so the owner
  lock still works. Its classifier adds latency to each tool call, which
  is measured against the first-words bar.
- **The model never sees a photo.** `list_photos` returns ids only; Ava
  sends the photos to the user itself after the answer. This keeps A3,
  and the gateway, which blocks content it can't scan, never has to
  pass an image.
- Photos are never reachable from the operator's side: the metadata role
  can't select `attachments`, so the privacy rule holds once real users
  arrive.
- MCP-backbone is reused as it is. Locally it needs
  `allow_private_targets` switched on, and its default of 5 queries an
  hour per workspace raised for a debugging session.

### Answer cache

Repeated questions are served from a cache (Arthur, 2026-12-03). An exact
repeat of a request is already caught by the idempotency key (I5); this
cache is for the same question asked again later.

- **Key:** owner, context, the cleaned-up question, and the owner's data
  version. The version goes up whenever that owner's entries or
  attachments change, so a changed answer never matches an old key, and
  no code has to remember to clear the cache.
- **Dates are fixed first:** "today" and "last month" become fixed dates
  before the key is built, worked out in the owner's time zone.
- **Exact matches only.** A semantic cache would serve "food in October"
  for "food in November".
- **Timer:** questions about an open period (including today or this
  month) expire after 1 hour, closed periods after 24 hours. The timer
  covers what the version can't see (exchange rates, whose date is also
  in the key), caps the damage of a missed version bump, and cleans up.
- **Where:** a Postgres table on Ava's content side, owner-scoped, deleted
  with everything else (A8). The pipeline sees only hit or miss.
- **Prompt prefix caching:** each context's system prompt is identical
  every time, so the model reuses its work on that shared beginning,
  which helps the first-words bar.
- **Not in v1:** precomputing answers ahead of time.

## 3. The ingest

Every hour, for each metadata table:

```text
1. read bookmark W from ingest_state
2. fetch rows WHERE updated_at > W - 15 min,
   in pages of 5,000, ordered by (updated_at, request_id)
3. write the page as a Parquet file into the lake
4. upsert each row on its key, only if the incoming updated_at is newer
5. apply new rows from `deletions`
6. move the bookmark to the max updated_at actually read
   (steps 4-6 commit together, as one transaction)
7. log the run: rows read, inserted, updated, deleted, duration
```

- **The bookmark moves last, with the data.** A crash before the commit
  leaves the bookmark where it was, so the next run redoes the window
  and the upsert makes that harmless. Moving it first would skip data
  for good.
- **The bookmark comes from the data's own time,** the newest
  `updated_at` read, not the ingest's clock, so clock differences between
  machines can't open a gap.
- **Only if newer:** the lookback re-reads old rows, and an old copy must
  never overwrite a newer one.
- **Backfill (P2)** is the same code with a fixed range instead of the
  bookmark, and it leaves the bookmark alone. Re-filling a loaded range
  changes nothing.
- **Lake files first** (Arthur, 2026-12-03). Each run's rows land as
  Parquet files (zstd-compressed), and the warehouse loads from them, so
  the warehouse can be rebuilt from the files at any time.
- **The lake keeps full history** (Arthur, 2026-12-03). The lake holds
  request logs, not expenses; expenses stay in Project 9's ledger and
  photos in Ava. A nightly job does two things:
  - **compaction:** the day's 24 hourly files become one file per table
    per day, so the lake never fills with thousands of tiny files;
  - **deletion rewrite:** daily files holding a deleted owner's rows are
    rewritten without them, so deletion reaches the lake within a day
    (N8).
- **Size:** about 33,000 rows a day (3,000 requests of about 10 steps), so
  roughly 1–2 MB a day and under 1 GB a year.

## 4. The warehouse and marts

Data moves through dbt layers, each with one job:

| Layer | Job |
|---|---|
| raw | Exact copies of the lake files, never edited by hand |
| staging | Cleaned: renamed, typed, one model per source table |
| intermediate | Worked out once: final status per request, attempts, rescued by a retry |
| marts | One per morning question, ready for the dashboard |

Facts are events (`fct_requests`, one row per request; `fct_steps`, one row
per step). Dimensions describe them (`dim_owner`: a keyed pseudonym plus
personal or business, never the real id; `dim_date`).

| Mart | Grain (one row is…) | Answers |
|---|---|---|
| `mart_failure_rate` | day × request kind × document type × context | Which fails most, and is it getting worse? |
| `mart_cost` | day × step kind × model | What a request costs, and which step eats it |
| `mart_retries` | day × step kind | How often we retry, and how often it rescues |
| `mart_latency` | hour × request kind | p50 and p95, first words, the burst |
| `mart_failure_labels` | failed request | Why runs fail (classifier labels) |
| `mart_accuracy` | eval run; day for thumbs | Is answering holding up? |
| `mart_refusals` | day × reason | Which gate refuses what |
| `mart_cache` | day | Hit rate and estimated money saved |

**Percentiles are never averaged.** A two-day p95 is not the mean of two
daily p95s; it depends on how many requests each day had. Percentiles are
always computed from request-level rows.

In BigQuery (ADR-001), `fct_requests` is partitioned by date and clustered
by request kind and context.

## 5. Orchestration, quality checks and alerts

Dagster runs the pipeline (ADR-002).

**Hourly:** extract each table → write lake files → load raw → dbt
staging → checks → marts → classify new failures → refresh the
dashboard.

**Nightly:** compaction and deletion rewrite of the lake (section 3),
then a deletion audit: rows left for every deleted owner, which must be 0
(phase 3).

| Check | Example | On failure |
|---|---|---|
| Block | Duplicate `request_id`, a missing key, an unknown status, a step with no request, an unknown `schema_version` | Marts are not updated; alert |
| Warn | Row count far from the usual for this hour | Alert and carry on (the burst is meant to look unusual) |
| Freshness | Ava's newest row is over 2 hours old | Alert: Ava may have stopped writing (dropped 2026-12-05, D26 addendum: the heartbeats tell) |

- **Retries are for things that heal themselves:** network and database
  errors retry 3 times with growing waits. A failed data check never
  retries; bad data is still bad five minutes later.
- **Alerts** go through systems-monitoring's Alertmanager to Telegram,
  tested offline with its Telegram stub. They fire on a run that failed
  after its retries, a failed block check, a freshness breach, and Ava's
  failure rate in the last hour reaching twice its 7-day normal.
  Alertmanager groups repeats into one alert per incident.

## 6. Failure modes and the 10x burst

Each failure below has a way to notice it and a planned outcome, so
nothing fails silently.

| Breaks | How we notice | What happens |
|---|---|---|
| Ollama down or slow | Model step timeouts | Retry ×2, then refuse with "try later"; failure-rate alert |
| Photo too big | Size check at the gate | Refused with a reason code |
| Ava's Postgres down | Ava's health check; ingest can't connect | Ava refuses requests; ingest retries ×3, then alerts |
| Ingest crashes mid-run | Run marked failed | The bookmark didn't move, so the next run redoes the window safely |
| Warehouse file broken | Queries fail | Rebuild from the lake |
| Same message sent twice | Idempotency key (I5) | The first result is returned |
| Late rows | — | The 15-minute lookback picks them up (section 3) |
| Ava's tables change shape | Schema version check | Block check: marts stay as they were; alert |

**Schema changes** (Arthur, 2026-12-04): every metadata row carries a
`schema_version`. Staging knows which versions it can read, and dbt
contracts pin each column's name and type. An unknown version or a
changed column fails a block check, so the marts keep their last good
state instead of loading garbage or crashing at 3 a.m.

### What breaks at 10x

The burst is about 1,250 requests in one hour (N6).

- **The pipeline doesn't notice.** That hour is about 12,500 step rows;
  DuckDB handles millions.
- **The model does.** One local model answers about one request at a
  time. At 5–10 s each, that is roughly 360–720 requests an hour, so a
  queue forms.

Who waits when there isn't enough model (Arthur, 2026-12-04):

- **Questions have the model to themselves.** In v1 attaching a photo
  uses no model, so nothing competes with a question.
- **Load shedding:** a question whose wait would push its answer past the
  15 s bar (N7) gets "busy, try again in a minute" instead of slowing
  everyone down. The limit comes from the bar, not a fixed wait, so the
  bar holds even in the burst (Arthur, 2026-12-04). It is recorded as a
  refusal with reason `overloaded`, so `mart_refusals` shows exactly when
  capacity ran out.

**At 100x, written down but not built:** add model capacity, either a
second model server or a cloud model with a spending cap (N1). The
pipeline needs no change until far beyond that.

## 7. Deletion, end to end

Every copy goes: the obvious ones, the hidden ones (backups, cache,
traces, lake files), and everything built from them (A8, N8).

**What counts as a deletion** (Arthur, 2026-12-04):

| Event | What is deleted |
|---|---|
| A user deletes their account | Everything they own personally |
| A business owner deletes the business | The business's records, not its members' personal ones |
| A member leaves a business | Nothing; they lose access and the records stay with the business |

**The flow.** The user asks, and it starts at once (Arthur, 2026-12-04):

```text
user asks to delete (through Project 9)  →  Ava, at once:
    owner marked deleted: no answers, no retrieval, cache cleared,
    nothing new written; still recoverable
grace period ends (or the user confirms)  →  Ava:
    content rows, index chunks, metadata rows deleted
    + the owner's encryption key destroyed (photos in old backups become unreadable)
    + a row written to `deletions`
pipeline, next hourly run:  the owner removed from the warehouse; marts rebuilt
pipeline, that night:       lake files rewritten without them; the audit must count 0
```

- **Grace period:** 3 days (Arthur, 2026-12-04); the user can undo during
  it. Ava stops using the
  data the moment they ask, so the period only delays the point of no
  return.
- **Backups** keep 7 days. Photos in them are unreadable once the key is
  gone; the plain rows (metadata, links) are removed by the 7-day
  expiry.
- **Traces** carry only the request id and the pseudonymous owner, never
  the raw user id or any content, and Jaeger keeps 7 days. Traces never
  hold anything that needs deleting.
- **The time budget:** grace period + 1 day for the lake + 7 days of
  backups must fit in 14 days (N8): 3 + 1 + 7 = 11 days, with 3 to
  spare.
- **Proof:** a test deletes a synthetic owner end to end and counts their
  rows and photos in Ava's tables, the cache, the lake, the warehouse and
  the marts.
  All must be 0 (phase 3). The nightly audit repeats the count.
