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
- **Ava** (`scripts/bench_ava.py`): a real `ava serve` on a throwaway database with the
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

## Results

<!-- results -->

Not run yet.
