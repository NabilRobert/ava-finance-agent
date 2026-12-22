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
  Ava's own front ends hold, the bot and the web back end, proving where the
  request comes from) and an idempotency key (catching repeats).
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
  marts are rebuilt without them, within 14 days, matching the tracker's
  bar (rule 7 below).

## The tracker's rules (D38)

Ava replaced the finance tracker, which is frozen and public:
[financed-the-tracker](https://github.com/NabilRobert/financed-the-tracker). Its
17 rules, as listed in its `docs/status.md` and `docs/planning/threat-model.md`
on `main`, are Ava's own requirements now. Each is **met**, **planned** (with
where) or **changed** on purpose (with the decision). Checked against the code
on 2026-12-06.

| # | Rule | In Ava | Status |
|---|---|---|---|
| 1 | Money as integers, never floats | `ledger_entries.amount_minor` is whole rupiah (BigInteger); costs are whole micro-dollars; a test fails on any float in the parser | Met |
| 2 | Ambiguous input gets a question, never a guess | An unclear amount becomes a `choose_amount` draft that asks which one (D20) | Met |
| 3 | Per-person row-level security | Ava filters every query by the owner from the request (gates G3 and G4), and Postgres row-level security is the second wall: Ava's login sees and writes only the owner its transaction is scoped to, none without a scope (migration 0021, `src/ava/database/owner_scope.py`, `tests/ava/database/test_row_security.py`) | Met |
| 4 | Least-privilege database logins | `ava_owner` migrates, `ava_app` runs Ava, `ava_pipeline` reads metadata only (`ops/db/roles.sql`, the migrations' grants); no login bypasses RLS | Met |
| 5 | Card, account and ID numbers in text are refused (T13) | `src/ava/parsing/sensitive.py`, from the tracker's `main`: card lengths, Luhn, grouped and worded forms, NIK, KTP and account words. Receipt photos, which carry such numbers, are kept as sent, sealed and never read (D10, gate line 6) | Met for text; changed for photos (D10) |
| 6 | Consent is recorded with the notice's version | Each acceptance is a row in `agreement_acceptances` with its version, channel and time, made with the registration in one transaction; the gates refuse anyone without one for the newest version that needs it (D35) | Met |
| 7 | Export and "delete my data", plus a retention purge | Deletion: 3-day grace, then `ava purge-deletions` (A8). Export: one ZIP of every entry as CSV and every receipt, from the Account page (`src/ava/exports.py`). Purge: `ava purge` drops week-old drafts, month-old idempotency keys, expired links, invites and cached answers, and 90-day-old Ask messages (`src/ava/deletion/retention.py`) | Met |
| 8 | Only an owner job deletes, at most two people a day, with an alert each time | Ava's login can't delete a user or a business (migration 0019); `ava purge-deletions` runs with the owner's login, deletes at most two a day and alerts the admin on each with a tag, never a name (`src/ava/deletion/owners.py`, `src/ava/deletion/owner_jobs.py`) | Met |
| 9 | A deletion survives a restore | Files: the owner's data key is deleted, so restored copies can't be read. Rows: the deletion list lives on its own volume, outside every backup, and a copy beside the backups only grows, of which the Mac keeps every version (D44); `ava deletions-reapply` deletes again whoever a restore brought back (`src/ava/deletion/restore_list.py`, `docs/backups.md`) | Met |
| 10 | Backups are encrypted and versioned, their key can't delete them, and a restore drill runs | Changed by D44 (no bucket could be had): `ops/backup/backup_ava.sh` streams `pg_dump` and the files through `age` into a folder on the server and keeps 7 nights; Arthur's Mac pulls a copy daily with `rsync --ignore-existing` (`pull_backups.sh`), so the server, which holds no login to the Mac, can't delete or overwrite the off-server copy; `restore_drill.sh` restores the newest into a throwaway Postgres and re-applies the deletion list. The restore path was tested locally; the SSH pull runs first in Arthur's first pull | Changed; the first pull and drill are Arthur's (`docs/backups.md`) |
| 11 | No content in logs, spans or alerts | Spans are allow-listed with no exception text (D26); step spans are tested to hold no question, answer or entry (D33); alerts carry service names, counts and error types only | Met |
| 12 | Per-person and reply rate limits | 10 questions and 30 entries per person per 10 minutes, refused as `rate_limited` (429) at the gate (`src/ava/limits/rate_limits.py`); the bot sends at most 1 message a second in one chat and 25 a second in total, and waits rather than drops (`src/bot/reply_limit.py`, D67); 30 questions a day per person, counted in Postgres (D66); plus the global model-slot limit (D25) and the $10 monthly budget spent as a daily slice (D65) | Met |
| 13 | Replay protection | Idempotency keys on every write (I5); a draft confirms once; sign-in links work once (D30); Telegram updates come by offset | Met |
| 14 | Media is downloaded only on request | The bot downloads a photo only when an approved person taps ✅ on its draft (`src/bot/buttons.py`); the web uploads only what the person picks | Met |
| 15 | Nothing is public, and images are pinned by digest | Nothing public: only Caddy faces the internet; Ava and the web listen on loopback (`ops/deploy/compose.prod.yaml`). Every base image is pinned by digest in the Dockerfiles, both compose files and CI; the guide says how to refresh a pin | Met |
| 16 | A real-data gate, plus an independent review | Ava's own gate (phase 3, seven lines), signed by Arthur on the deployed commit. An independent security review of the tracker rules slice was held on 2026-12-06 by a reviewer that saw only the code: no cross-owner read or write; nine findings (backups uploading a failed dump, the drill failing under row-level security, a tampered deletion list, strangers stalling the bot, the owner's login in the shared `.env`, a deletion left off the list after a failure, export memory, the 14-day cap, one unpinned image), all fixed with tests before merging (D38) | Review: met. Gate: phase 3, at deploy |
| 17 | A held-out parser corpus | The tracker's `dev.jsonl` and `holdout.jsonl` are in `src/ava/parsing/corpus/`, scored by `tests/ava/parsing/test_corpus.py` on every run, with the tracker's thresholds | Met |

## Where the data comes from

- **Volume:** a seeded generator writes records of what Ava would have
  done. It calls no model and costs nothing.
- **Genuine failures:** the real Ava runs about 200 requests on a local
  model (Ollama), once, for the eval set.
