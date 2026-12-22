"""The offline suite's command (D34): `uv run python -m evals run`, then `... compare`.

    run       ask every case of a real Ava on this machine and write a summary
    compare   the gate: did a candidate summary get answers right less often than a baseline,
              or miss the holdings bars (bars.py)?

Exit codes for compare follow agent-eval-harness: 0 no regression, 1 regression (or a
missed bar), 2 the runs can't be compared.
"""

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer

from ava.database.engines import make_engine
from ava.limits.budget import MICROUSD_PER_USD, spent_microusd
from ava.settings import AvaSettings
from evals.bars import bar_failures
from evals.gate import EXIT_OK, EXIT_REGRESSION, Counts, compare
from evals.run import SuiteRun, run_suite, write_summary

app = typer.Typer(help="Ava's offline suite: known answers, graded the way Ava grades live.")
GATED_SCORER = "right"


async def _run(run: SuiteRun, out: Path) -> None:
    settings = AvaSettings()
    url = settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL")
    engine = make_engine(url)
    try:
        async with engine.connect() as connection:
            spent_before = await spent_microusd(connection)
        summary = await run_suite(settings, engine, run)
        async with engine.connect() as connection:
            spent = await spent_microusd(connection) - spent_before
    finally:
        await engine.dispose()
    summary["spent_usd"] = round(spent / MICROUSD_PER_USD, 4)
    write_summary(summary, out)
    for name, share in sorted(summary["shares"].items()):
        typer.echo(f"{name:<20} {share:.0%}")
    typer.echo(f"spent ${summary['spent_usd']} · summary in {out} · logs in {run.log_dir}")


@app.command()
def run(
    epochs: Annotated[int, typer.Option(min=1, help="times each case is asked")] = 1,
    limit: Annotated[int | None, typer.Option(min=1, help="only the first N cases")] = None,
    kind: Annotated[
        list[str] | None, typer.Option(help="only cases of this kind; repeat for more")
    ] = None,
    out: Annotated[Path, typer.Option(help="where the summary goes")] = Path(
        "evals/results/latest.json"
    ),
) -> None:
    """Asks every case of a real Ava (priced model calls, under Ava's daily cap)."""
    asyncio.run(_run(SuiteRun(epochs=epochs, limit=limit, kinds=tuple(kind or ())), out))


def _counts(path: Path) -> Counts:
    """(right, graded) per case, from a summary that `run` wrote."""
    cases: dict[str, dict[str, list[int]]] = json.loads(path.read_text())["cases"]
    counts: Counts = {}
    for case, scores in cases.items():
        if GATED_SCORER in scores:
            passes, graded = scores[GATED_SCORER]
            counts[case] = (passes, graded)
    return counts


@app.command("compare")
def compare_runs(baseline: Path, candidate: Path) -> None:
    """The gate on `right`: exit 1 if the candidate is right less often than the baseline,
    or misses a holdings bar."""
    verdict = compare(_counts(baseline), _counts(candidate))
    missed = bar_failures(json.loads(candidate.read_text()))
    typer.echo(
        f"{verdict.note}: change {verdict.change:+.1%} "
        f"(95% {verdict.low:+.1%} to {verdict.high:+.1%}), z={verdict.z:.2f}"
    )
    if verdict.broken:
        typer.echo("always right before, never now: " + ", ".join(verdict.broken))
    for failure in missed:
        typer.echo(f"missed a bar: {failure}")
    if missed and verdict.exit_code == EXIT_OK:
        raise typer.Exit(EXIT_REGRESSION)
    raise typer.Exit(verdict.exit_code)


if __name__ == "__main__":
    app()
