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
