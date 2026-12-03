# Phase 5: Decisions

Each decision lists the options it beat. **Settled** means Arthur chose
it, on the date given. Requirement numbers point to phase 2.

## D1: Ava is a separate service in this repo (settled 2026-12-03)

Project 9 calls Ava through one contract, after its real-data gate.

- **Beat:** building Ava inside Project 9's repo (ties this schedule to
  Project 9's security gate, and two sessions would share one repo);
  building it here and moving it later (double work).

## D2: Traces use agent-observability; the repos stay separate (settled 2026-12-03)

Ava emits spans with agent-observability's span conventions, viewed in
its Jaeger setup. Dashboard rows carry the trace id, so a failed request
opens its timeline.

- **Beat:** merging this pipeline into agent-observability, or the
  reverse. They answer different questions (one request's timeline
  versus trends over weeks), keep data for different times, and each
  repo has one owner and one story.

## D3: Failure labels in Label Studio, with agent drafts (settled 2026-12-03)

- **Reused:** Label Studio (Apache-2.0, runs in Docker), with its text
  classification template and pre-filled predictions.
- **Beat:** a custom labelling page (more to build); labels from an agent
  alone (circular: the classifier would be graded against another
  model).

## D4: The tracker moves from WAHA to Telegram (settled 2026-12-03; Project 9's change)

Arthur's decision, made in this project's chat and forwarded to Project
9's session, which owns the change and its ADR. It matters here because
Telegram bots download a photo only when asked, which makes A1 safe by
default.

## D5: Multi-index retrieval, all three indexes in v1 (settled 2026-12-03)

A router picks one or more sources per question (A5):

| Source | Tool | Why this tool |
|---|---|---|
| Entries (amounts, dates, categories) | A read-only SQL tool | Totals are sums; vector search gets sums wrong |
| Attachment text (bills, receipts) | A hybrid index: keyword plus vector | Keyword finds exact names and invoice numbers; vector finds loose phrasing |
| Help and money tips, per context | A small vector index | Different content for personal and business requests |

Every query is filtered by owner (A9), and retrieval is scored on its own
before the answer is judged (phase 3).

- **Beat:** dropping the help index for v1 (less to build, but Arthur
  wants the full set); SQL only (loses search over bill text).
- **Open (later in phase 5):** where the vectors live (pgvector in Ava's
  Postgres, or a separate vector store) and which embedding model runs
  locally.
