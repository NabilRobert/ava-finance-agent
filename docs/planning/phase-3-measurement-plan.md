# Phase 3: Measurement plan

**Status (2026-12-03):** the bars below were fixed with Arthur before any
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
| Masking (A3) | Recall on card, account and ID numbers in the eval set | 100%; otherwise Ava refuses the photo |
| Burst (N5, N6) | Dashboard lag during the 10x hour | under 1 hour |
| Speed (N7) | p95 time until the whole answer is shown, on a laptop | under 15 s |
| First words | p95 time until the first words of a streamed answer appear | under 3 s |
| Cache | Stale answers served (ask, add an entry, ask again) | 0 |

## Reported, with a target

| What | Number | Target |
|---|---|---|
| Reading (A2) | Share of fields read right: amount, date, merchant, currency | 90% or more |
| Mismatch flag (A4) | Precision and recall | report both |
| Retrieval (A5) | Did the router fetch the right rows and chunks (recall at k) | report |
| Answers (A5) | Correct, and based only on what was retrieved | report both |
| Chunking (A5) | Recall at 5: structure-based chunks versus plain 500-token cuts | the winner ships |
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
| Reading | about 150 synthetic documents, 50 per type | the generator, which knows every field it wrote |
| Answering | about 60 questions over synthetic users | written with their expected rows and answer |
| Failures | 40–50 failed runs from the real Ava on a local model | Arthur's labels (see below) |

**Labelling the failures:** Arthur gives the final label for every run,
in Label Studio. An agent pre-fills a draft label, because an agent's
labels alone would measure agreement between two models, not
correctness. The first 10 runs are labelled without drafts; comparing
them with the drafts shows whether the drafts nudge the labels.

All eval content is synthetic, so it is safe to read. Real users' content
is never used for evaluation (N4).
