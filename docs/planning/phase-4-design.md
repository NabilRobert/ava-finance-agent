# Phase 4: Design

**Status (2026-12-03):** written with Arthur piece by piece. Requirement
numbers point to phase 2, decisions to phase 5.

## The whole system

```mermaid
flowchart LR
    tg[Telegram] --> p9[Project 9 tracker]
    p9 -- "request + caller key + idempotency key" --> ava[Ava service]
    ava --> model[Local model, Ollama]
    ava --> content[(Content tables: photos, text, indexes)]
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
```

## 1. The data model

Ava's Postgres is split in two, and the database enforces the split.

| Content tables (never leave Ava) | Metadata tables (the pipeline may read) |
|---|---|
| `attachments` (encrypted photo, masked text) | `requests`: request id, user id, business id, kind, document type, status, refusal reason, times, trace id, `updated_at` |
| `index_chunks` (the three indexes) | `steps`: request id, attempt, step kind, status, error type, latency, tokens, model, estimated cost |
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
    subgraph attach [Attach: runs in the background]
        a1[Gate G1-G5] --> a2[Reply 'received' with the request id]
        a2 --> a3[Queue] --> a4[Store photo, encrypted]
        a4 --> a5[Read text, OCR] --> a6{Mask numbers: sure?}
        a6 -- no --> a7[Refuse]
        a6 -- yes --> a8[Pull fields] --> a9{Matches the entry?}
        a9 -- no --> a10[Flag mismatch] --> a11
        a9 -- yes --> a11[Chunk and add to attachment index]
        a11 --> a12[Tell the tracker it's done]
    end
    subgraph ask [Ask: live, streamed]
        q1[Gate G1-G5] --> q2[Prompt for the context]
        q2 --> q3[Router picks sources] --> q4[Fetch, filtered by owner]
        q4 --> q5[Model streams the answer] --> q6[Citations and grounding check]
        q6 --> q7[Thumbs up or down later]
    end
```

- **Nobody waits on a photo.** Attach replies at once and works through
  a queue (Arthur, 2026-12-03).
- **Ask streams.** The reply appears word by word (the bot edits its
  message as the answer grows), so the first words show in a second or
  two even when the whole answer takes longer. The model is kept loaded
  between requests, because loading it cold costs several seconds.
- **Streaming versus the grounding check:** the check can only run once
  the answer is complete. An answer that fails it is edited to carry a
  visible warning, and the failure is recorded.
- **Retries:** model and OCR timeouts retry up to 2 times, waiting 1 s then
  4 s. Masking never retries; if it isn't sure, it refuses. Each retry is
  a numbered attempt under the same request id.
- **Citations:** every answer lists the entries and attachments it used,
  so the user can open the bill. An answer citing nothing, or something
  it didn't retrieve, is flagged as ungrounded.
