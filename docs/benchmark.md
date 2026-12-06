# Benchmark: the speed and burst bars

Phase 3 fixed the bars before any code: an answer's whole text in under 15 s at p95
(N7), its first words in under 3 s at p95, and a dashboard lag under 1 hour in the 10x
hour (N5, N6). D15 put the benchmark's local side on Ollama, at $0; the hosted side
(gpt-5-mini) was measured in the real runs ([real-runs.md](real-runs.md)).

## How it was run

- **The pipeline** (`scripts/bench_pipeline.py`): two synthetic days of about 3,000
  requests with a 10x hour (1,250 requests), loaded up to the hour before it; then three
  hourly runs (the hour before, the burst hour, the hour after), each the hourly job's
  code: the ingest of that hour, then `dbt build`. The worst lag is the gap between
  runs (1 hour) plus the run itself: a request that arrives just after a run waits for
  the next one.
- **Yosan** (`scripts/bench_ava.py`): a real `ava serve` on a throwaway database with the
  real runs' synthetic people, answering with qwen3.5:4b on the laptop's Ollama with one
  model slot, and embedding questions with SumoPod's text-embedding-3-small as production
  does (Arthur, 2026-12-04; a fraction of a cent, reported below). qwen3.5:4b ran with
  reasoning off (`none`); gpt-5-mini runs at `minimal` (D15), so the local and hosted
  numbers are not like for like. Three passes:
  - 60 different questions, one at a time;
  - the same 60 again, which the answer cache answers;
  - the 10x hour's arrival rate (1,250 an hour, random arrivals) with the cache cleared
    first, where load shedding refuses what would miss the 15 s bar.
- `scripts/bench_summary.py` writes the tables below from the raw outcomes in
  `data/benchmark/`, which are not committed.

## What the numbers say (run of 2026-12-05)

| Bar | Local qwen3.5:4b | Hosted gpt-5-mini (real runs) | Verdict |
|---|---|---|---|
| Whole answer p95 under 15 s (N7) | 24.9 s | 12.5 s | Met on the hosted model Yosan uses; not on a laptop model |
| First words p95 under 3 s | 14.3 s | 8.0 s | Missed on both: tool calls come before the first word |
| Dashboard lag in the 10x hour under 1 hour | 60.1 min worst case | (same pipeline) | The burst adds nothing (5 s a run, like any hour); the hourly schedule itself makes the worst case 60 min plus the run |

- **The cache works where it applies:** on the repeat pass 28 questions came from the cache,
  and first words p50 dropped from 6.8 s to 0.2 s. Only grounded answers are kept (38 of the
  first 60), and a timeout or an ungrounded answer is asked again. Why 10 grounded answers
  missed on the repeat is still to explain.
- **Load shedding held the line it can hold:** at 10x arrivals with one model slot, 138 of
  194 questions were refused at once as `overloaded` instead of queueing; no admitted answer
  waited behind another. Those admitted still had a p95 of 19.7 s, because one local answer
  is itself slow; shedding prevents a queue, not a slow model.
- **What breaks the bar locally:** 19 of the 52 failed runs hit the 30 s answer deadline and
  32 were ungrounded (citations the model didn't retrieve). Those runs were lost with the
  worktree they were saved in, so Yosan's pass (`bench_ava.py`) was run again on
  2026-12-07 to make the labelling set: 50 failed runs, 10 at the deadline and 40
  ungrounded ([labelling.md](labelling.md)). The tables here are still the 2026-12-05 run.
- **Bugs the benchmark found, fixed with tests:** two slow answers locked the load shedder
  until a restart (a free slot now always admits); a model that kept streaming held an
  answer for minutes (one 30 s deadline per answer); the report itself was lost to a
  Decimal (the spend is a float now).
- **Cost:** $0.000013 of SumoPod embeddings, under the benchmark's own $0.05 cap; it belongs
  in the project's $3 total.

## Results

<!-- results -->

### Yosan on qwen3.5:4b (local Ollama, $0)

Bars: whole answer p95 under 15 s (N7), first words p95 under 3 s. The burst ran for 10 minutes. qwen3.5:4b ran with reasoning off ("none"); gpt-5-mini runs at "minimal" (D15), so the two are not like for like. Embeddings came from SumoPod: $0.00001 in all.

| Pass | Asked | Answered | Grounded | Shed | Failed | Cache hits | Whole p50 | Whole p95 | First words p50 | First words p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| 60 questions, one at a time | 60 | 51 | 38 | 0 | 9 | 1 | 9.5 s | 24.9 s | 6.8 s | 14.3 s |
| the same 60 again (the cache answers) | 60 | 56 | 44 | 0 | 4 | 28 | 1.5 s | 19.8 s | 0.2 s | 10.7 s |
| the 10x hour's arrival rate, one model slot | 194 | 50 | 42 | 138 | 6 | 13 | 5.5 s | 19.7 s | 3.5 s | 8.2 s |

### The pipeline in the 10x hour

| Hour | Requests | Steps | Ingest | dbt build | Worst lag |
|---|---|---|---|---|---|
| 2026-12-02 11:00 | 186 | 1011 | 0.06 s | 4.57 s | 60.1 min |
| 2026-12-02 12:00 | 1244 | 6112 | 0.13 s | 4.66 s | 60.1 min |
| 2026-12-02 13:00 | 225 | 1263 | 0.07 s | 4.58 s | 60.1 min |
