# Phase 3: Measurement plan

**Status (2026-12-04):** the bars below were fixed with Arthur before any
code exists, so results can't pick their own bar. Requirement numbers
point to phase 2.

## Pass or fail (any miss is a bug)

| What | Number | Bar |
|---|---|---|
| Re-run (P1) | Rows changed when the same load runs twice | 0 |
| Backfill (P2) | Duplicate rows after backfilling a range | 0 |
| Deletion (A8, N8) | Rows left anywhere for a deleted owner | 0 |
| Isolation (A9, G4) | Times one owner retrieved another's data | 0 |
| Admission (G1–G5) | Requests that skipped a gate | 0 |
| Photo access (A3) | Times a photo reached anyone but its owner, a model, or the pipeline | 0 |
| Burst (N5, N6) | Dashboard lag during the 10x hour | under 1 hour |
| Speed (N7) | p95 time until the whole answer is shown, on a laptop | under 15 s |
| First words | p95 time until the first words of a streamed answer appear | under 3 s |
| Cache | Stale answers served (ask, add an entry, ask again) | 0 |

## Reported, with a target

| What | Number | Target |
|---|---|---|
| Retrieval (A5) | Did the router fetch the right rows and chunks (recall at k) | report |
| Answers (A5) | Correct, and based only on what was retrieved | report both |
| Chunking (A5) | Recall at 5 on the help index: cuts by heading versus plain 500-token cuts | cut (D51): each help page is under 500 tokens, so plain cuts keep it whole and there is nothing to compare; cuts by heading ship |
| Cache | Hit rate, and the estimated model cost it saved | report |
| Feedback (A7) | Thumbs up share | a sanity signal, not a statistic |

## The failure classifier must earn its place (P8)

- First, a **rule baseline**: the simplest mapping from error type to
  label.
- The LLM classifier is scored per label against the same eval set.
- **Bar:** the LLM beats the rule baseline by at least 10 points of
  macro-F1, or the rule ships instead.

## Eval sets

| Set | Size | Truth comes from |
|---|---|---|
| Answering | about 60 questions over synthetic users | written with their expected rows and answer |
| Failures | 40–50 failed runs from the real Ava on a local model | Arthur's labels (see below) |

**Labelling the failures:** Arthur gives the final label for every run,
in Label Studio. An agent pre-fills a draft label, because an agent's
labels alone would measure agreement between two models, not
correctness. The first 10 runs are labelled without drafts; comparing
them with the drafts shows whether the drafts nudge the labels.

All eval content is synthetic, so it is safe to read. Real users' content
is never used for evaluation (N4).

## Moved to v2, with photo reading (Arthur, 2026-12-04)

- Masking recall on card, account and ID numbers: 100%, otherwise refuse.
- Reading: 90% or more of fields read right, on about 150 synthetic
  documents.
- Mismatch flag: precision and recall.

## Ava's real-data gate (Arthur, 2026-12-04)

Until Arthur signs every line on the deployed commit, only made-up data
goes through Ava, his own included.

| # | Line | Proven by |
|---|---|---|
| 1 | Isolation: no owner sees another's entries or photos, through any tool | The isolation test at 0, plus a red-team pass on the MCP tools |
| 2 | Photos never reach a model, the pipeline or the operator | The photo-access test at 0 |
| 3 | Deletion completes within 14 days, and a restore doesn't bring it back | The end-to-end deletion test, then a restore test |
| 4 | Backups are encrypted and kept 7 days; a restore is tested and timed | A rehearsal |
| 5 | Only the web app (HTTPS) and SSH, for the backup pull, are reachable from outside; the bot only calls out to Telegram (reworded 2026-12-13: the web app came after this line was written) | A port probe |
| 6 | The consent notice says what is stored (photos as sent, encrypted, visible only to their owner), that questions and the entries used to answer them go to an outside model provider, who sees what, and how to delete it | Arthur signs the text; each person's consent is recorded |
| 7 | The gate's checks are re-run on the deployed commit | The CI run, linked in the sign-off |
