"""Turns the benchmark's outcomes into docs/benchmark.md: the speed and burst bars.

Reads data/benchmark/ava.json (bench_ava.py) and data/benchmark/pipeline.json
(bench_pipeline.py). Numbers only, never a question or an answer: the summary is committed.

    uv run python scripts/bench_summary.py
"""

import json
import statistics
from pathlib import Path
from typing import Literal, TypedDict

AVA_OUTCOMES = Path("data/benchmark/ava.json")
PIPELINE_RUNS = Path("data/benchmark/pipeline.json")
SUMMARY = Path("docs/benchmark.md")
PERCENTILE_CUTS = 100
SPEED_BAR_SECONDS = 15.0  # N7
FIRST_WORDS_BAR_SECONDS = 3.0  # phase 3
type PassName = Literal["speed", "repeat", "burst"]
PASSES: dict[PassName, str] = {
    "speed": "60 questions, one at a time",
    "repeat": "the same 60 again (the cache answers)",
    "burst": "the 10x hour's arrival rate, one model slot",
}


class OutcomeJson(TypedDict):
    """One question's outcome as real_runs.py writes it (its Outcome, through asdict)."""

    kind: str
    http_status: int
    final_event: str  # "done", "error", "refused" or "client_error"
    reason: str | None  # a refusal's reason; None for any other ending
    is_grounded: bool | None  # None when there was no answer to grade
    seconds_to_first_text: float | None  # None when no text came
    seconds_total: float
    request_id: str | None  # None when Ava gave none (a client error)


class AvaReport(TypedDict):
    """data/benchmark/ava.json, as bench_ava.py writes it."""

    burst_minutes: float
    cache_hits: dict[PassName, int]
    failed_runs_saved: int
    spent_usd: float
    speed: list[OutcomeJson]
    repeat: list[OutcomeJson]
    burst: list[OutcomeJson]


class PipelineRun(TypedDict):
    """One hourly run in data/benchmark/pipeline.json (bench_pipeline.py: HourlyRun)."""

    hour: str
    requests_read: int
    steps_read: int
    ingest_seconds: float
    dbt_seconds: float
    worst_lag_minutes: float


def percentile(values: list[float], percent: int) -> float | None:
    if len(values) < 2:
        return values[0] if values else None
    return statistics.quantiles(values, n=PERCENTILE_CUTS, method="inclusive")[percent - 1]


def _seconds(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f} s"


def _pass_row(name: PassName, outcomes: list[OutcomeJson], hits: int) -> str:
    answered = [outcome for outcome in outcomes if outcome["final_event"] == "done"]
    whole = [outcome["seconds_total"] for outcome in answered]
    first = [
        outcome["seconds_to_first_text"] for outcome in answered if outcome["seconds_to_first_text"]
    ]
    shed = sum(outcome["reason"] == "overloaded" for outcome in outcomes)
    grounded = sum(bool(outcome["is_grounded"]) for outcome in answered)
    failed = len(outcomes) - len(answered) - shed
    cells = [
        PASSES[name],
        str(len(outcomes)),
        str(len(answered)),
        str(grounded),
        str(shed),
        str(failed),
        str(hits),
        _seconds(percentile(whole, 50)),
        _seconds(percentile(whole, 95)),
        _seconds(percentile(first, 50)),
        _seconds(percentile(first, 95)),
    ]
    return "| " + " | ".join(cells) + " |"


def ava_table(report: AvaReport) -> list[str]:
    header = (
        "| Pass | Asked | Answered | Grounded | Shed | Failed | Cache hits | Whole p50 | "
        "Whole p95 | First words p50 | First words p95 |"
    )
    lines = [header, "|---" * 11 + "|"]
    for name in PASSES:
        lines.append(_pass_row(name, report[name], report["cache_hits"][name]))
    return lines


def pipeline_table(runs: list[PipelineRun]) -> list[str]:
    lines = [
        "| Hour | Requests | Steps | Ingest | dbt build | Worst lag |",
        "|---|---|---|---|---|---|",
    ]
    for run in runs:
        lines.append(
            f"| {run['hour']} | {run['requests_read']} | {run['steps_read']} | "
            f"{run['ingest_seconds']} s | {run['dbt_seconds']} s | {run['worst_lag_minutes']} min |"
        )
    return lines


def main() -> None:
    report: AvaReport = json.loads(AVA_OUTCOMES.read_text())
    runs: list[PipelineRun] = json.loads(PIPELINE_RUNS.read_text())
    intro = SUMMARY.read_text().split("<!-- results -->")[0]
    results = [
        "<!-- results -->",
        "",
        "### Yosan on qwen3.5:4b (local Ollama, $0)",
        "",
        f"Bars: whole answer p95 under {SPEED_BAR_SECONDS:.0f} s (N7), first words p95 under "
        f"{FIRST_WORDS_BAR_SECONDS:.0f} s. The burst ran for {report['burst_minutes']:g} minutes. "
        'qwen3.5:4b ran with reasoning off ("none"); gpt-5-mini runs at "minimal" (D15), '
        "so the two are not like for like. Nothing is embedded since D124: "
        f"${report['spent_usd']:.5f} spent in all.",
        "",
        *ava_table(report),
        "",
        "### The pipeline in the 10x hour",
        "",
        *pipeline_table(runs),
        "",
    ]
    SUMMARY.write_text(intro + "\n".join(results))
    print(f"wrote {SUMMARY}")


if __name__ == "__main__":
    main()
