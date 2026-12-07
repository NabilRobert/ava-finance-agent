# Labelling the failed runs (Arthur's part of slice 6)

The eval set for the failure classifier (phase 3) is 40–50 failed runs of the real Yosan on
a local model, each labelled by Arthur in Label Studio (D3). The classifier must beat the
rule baseline by 10 points of macro-F1 on these labels in slice 7. About 2–3 hours.

Everything here is synthetic: the people, their entries and the questions come from
`src/world/`. Real users' content is never labelled (N4).

## What is ready

| File | What it is |
|---|---|
| `data/benchmark/failed_runs.json` | The failed runs, saved by the benchmark (`scripts/bench_ava.py`) before it drops its database |
| `data/label-studio/tasks.json` | The same runs as Label Studio tasks, made by `scripts/label_studio_tasks.py` |
| `ops/label-studio/config.xml` | The labelling screen: one label per run from the rule baseline's list, plus "other" and a note |

Each task shows the synthetic question, then every step the run took and how it ended
(the error type of a failed step, the attempt, the time). The first 10 tasks have no draft.
The rest carry a draft label from qwen3.5:4b on the local Ollama, so comparing your first
10 with the drafts shows whether drafts nudge your labels (phase 3).

## How to start

1. If `data/label-studio/tasks.json` is missing, make it (after the benchmark has run):

   ```bash
   uv run python scripts/label_studio_tasks.py
   ```

2. Start Label Studio, on this Mac only. The first run downloads its image, about 355 MB
   (Apache-2.0):

   ```bash
   docker run --rm -p 127.0.0.1:8081:8080 -v "$PWD/data/label-studio:/label-studio/data" heartexlabs/label-studio:1.23.2
   ```

3. Open http://127.0.0.1:8081 (8080 is the local web app), sign up locally (the account stays on this Mac), and create
   a project named "Yosan failed runs".
4. In the project's **Settings > Labeling Interface > Code**, paste
   `ops/label-studio/config.xml` and save.
5. **Import** `data/label-studio/tasks.json`.
6. Label in order. Do the first 10 before you look at any draft. For each run, pick the label
   that says why it failed; use "other" with a note if none fits.
7. When done, **Export** as JSON to `data/label-studio/labels.json`. Slice 7 scores the
   classifier and the rule baseline against it.
8. Stop Label Studio with Ctrl-C. Your labels stay in `data/label-studio/`, which is never
   committed.
