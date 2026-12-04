# Phase 2: Requirements and constraints

**Status (2026-12-04):** settled with Arthur. Tests and decisions point to
these numbers ("this test proves P2").

## Identity and tenancy (I)

- **I1** Every record (entry link, attachment, index chunk, request) carries
  a `user_id`.
- **I2** A business request also carries a `business_id`. A record is owned
  by a user or by a business, never both; a database check enforces it.
- **I3** A membership table links users to businesses, with the roles owner
  and member.
- **I4** Every request gets a `request_id` minted by Ava (UUIDv7, time
  ordered). Retries stay under it as numbered attempts, and the trace id
  is stored next to it.
- **I5** The caller sends an idempotency key with each request. A repeated
  key returns the first request's result; the work is not done twice.

## Admission checks (G)

Every request passes these gates in order before Ava does any work
(Arthur, 2026-12-03). A request that fails one is refused with a reason
code, and the refusal is recorded as metadata, so the pipeline can count
refusals by reason.

- **G1** The request carries both keys: the caller's key (a secret only
  Project 9 holds, proving where the request comes from) and an
  idempotency key (catching repeats).
- **G2** A request that records a transaction carries `transaction_name`
  and `transaction_amount` (whole minor units, plus a currency code).
- **G3** The `user_id` exists.
- **G4** If the request carries a `business_id`, the `user_id` is a member
  of that business.
- **G5** Only then is the idempotency key looked up, so a refused request
  never uses up a key.

## Ava (A)

- **A1** Attach a photo or a PDF to an entry, within a size limit. The
  file stays a file.
- **A2** The user tags each attachment with its document type when
  attaching: receipt, bill or transfer screenshot. Ava doesn't read the
  photo in v1 (Arthur, 2026-12-04).
- **A3** Photos are stored as sent, shrunk and encrypted under the
  owner's key; shown only to their owner, never sent to a model, never
  seen by the pipeline. Masking comes with photo reading in v2.
- **A4** (v2) Flag an entry whose amount doesn't match its attachment.
- **A5** Answer questions through a router: a read-only SQL tool over
  entries and a help index per context. The answer returns the photos
  linked to the entries it used. Ava's tools are served over MCP, each
  call locked to the owner who asked.
- **A6** The request's context (personal or one business) picks the
  system prompt.
- **A7** Take a thumbs up or down on an answer.
- **A8** Delete everything an owner has: rows, index chunks, and their
  encryption key, so old backups can't be read. Ava stops using the data
  the moment the user asks; the hard delete follows a short grace period
  in which the user can undo.
- **A9** One owner never retrieves another's data, through any index.

## Pipeline (P)

- **P1** Ingest new and changed records incrementally (watermark plus
  upsert on `request_id`). Re-running a load changes nothing.
- **P2** Backfill any date range with no duplicates.
- **P3** Load into a warehouse.
- **P4** Build marts that answer the six morning questions in phase 1.
- **P5** Quality checks (tests, freshness, row counts) stop a bad load
  before the marts change.
- **P6** Run on a schedule, with retries and an alert when a run fails.
- **P7** A dashboard over the marts.
- **P8** A failure classifier that reads metadata only.
- **P9** Traces for every Ava request and every pipeline run.
- **P10** The operator reads Ava's metadata tables through MCP-backbone,
  logged in with the read-only metadata role. Photos are never reachable
  from the operator's side.

## Non-functional (N)

- **N1 Cost:** Ava answers with a paid model (gpt-5-mini through SumoPod),
  under a hard cap of $3 for the project until Jan 10 (Arthur, 2026-12-04).
  Ava adds up its spend from token counts and the price list, and stops
  calling the model at the cap (refusal reason `budget_exhausted`).
  Everything else stays at $0.
- **N2 Runs locally:** `docker compose up` on a laptop.
- **N3 Reproducible:** a fresh clone rebuilds the dashboard from sample
  data.
- **N4 Privacy:** the pipeline sees metadata only; never document text,
  amounts, merchant names or images, not even redacted. Real data only
  after Ava's own real-data gate (Arthur, 2026-12-04). A question and the
  entries retrieved to answer it go to the model provider (SumoPod);
  photos never do.
- **N5 Freshness:** the dashboard is at most about an hour behind (hourly
  batch).
- **N6 Scale:** the synthetic world has about 500 users and some
  businesses, about 3,000 requests a day, and a burst of 10x within one
  hour (payday, quarter-end).
- **N7 Speed:** Ava's answers have a p95 under 15 seconds, measured end to
  end with the hosted model (network included).
- **N8 Deletion:** a deleted owner's rows leave the pipeline's copy and the
  marts are rebuilt without them, within 14 days, matching Project 9.

## Where the data comes from

- **Volume:** a seeded generator writes records of what Ava would have
  done. It calls no model and costs nothing.
- **Genuine failures:** the real Ava runs about 200 requests on a local
  model (Ollama), once, for the eval set.
