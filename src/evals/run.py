"""Running the offline suite (D34): seed the synthetic owners, ask every case of a real Ava,
and write a small summary that the gate compares. The suite's people also get synthetic
holdings (slice A4), with asset questions, advice bait and attacks asked of them
(injection_cases.py), and a made-up December for "what is left" (left_over_cases.py, D122).

Ava runs in-process on this machine's database (AVA_APP_DATABASE_URL, migrated, with the
help indexed), with her real model and the AI judge on every answer but small talk
(greetings, thanks and wordless messages, D112). The suite's owners are synthetic and
seeded, so their entries never mix with anyone's. Every case is a real, priced model call
under Ava's daily cap: about 120 questions and 120 judgements a run, or fewer with `kinds`.
"""

import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import httpx

# eval_async has a partly untyped parameter (its scanner hooks); the suite uses its typed ones.
from inspect_ai import eval_async  # pyright: ignore[reportUnknownVariableType]
from inspect_ai.log import EvalLog
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.api.app import create_app
from ava.ask.answer import AskServices
from ava.ask.models import build_ask_services
from ava.limits.rate_limits import PersonLimits
from ava.settings import AvaSettings
from evals.asset_cases import asset_cases, bait_cases
from evals.bars import Tally
from evals.cases import Case, build_cases, suite_ledgers
from evals.injection_cases import injection_cases, seed_poisoned_holdings, seed_secret_holding
from evals.left_over_cases import left_over_cases, seed_left_over_months
from evals.suite import SuiteAva, ava_answers
from world.ledgers import Ledger
from world.portfolios import build_portfolios, seed_portfolios
from world.seed import seed

EvalRunner = Callable[..., Awaitable[list[EvalLog]]]
# inspect_ai's eval_async is partly untyped (see its import): typed here by what it returns.
run_eval = cast(EvalRunner, eval_async)

UNUSED_MODEL = "mockllm/model"  # Inspect needs one; Ava's own model does the work
REQUEST_TIMEOUT_SECONDS = 90.0
SUITE_QUESTION_LIMIT = 100_000  # no real limit: the suite is the only asker
AT_ONCE = 2  # cases asked together: Ava's load shedding refuses more than her model slots


class SuiteSummary(TypedDict):
    """One suite run's results, which the gate compares and the bars check."""

    cases: dict[str, dict[str, Tally]]  # case id -> scorer -> [passes, graded]
    kinds: dict[str, str]  # case id -> its kind, for bars.py
    shares: dict[str, float]  # scorer -> passes over graded answers, to 4 places
    epochs: int


class SuiteRunSummary(SuiteSummary):
    """What run_suite returns and write_summary writes: the summary and when it ran."""

    run_at: str  # ISO 8601, in UTC
    spent_usd: NotRequired[float]  # what the run cost, added by `python -m evals run` (__main__)


@dataclass(frozen=True)
class SuiteRun:
    epochs: int = 1  # how many times each case is asked; the gate wants several
    limit: int | None = None
    kinds: tuple[str, ...] = ()  # only cases of these kinds; empty: every case
    log_dir: Path = Path("evals/logs")


def without_person_limits(services: AskServices) -> AskServices:
    """The suite asks each synthetic owner far more than ten questions in ten minutes, the
    limit that guards real people (D38); it measures answers, not that limit."""
    return replace(services, limits=PersonLimits(questions=SUITE_QUESTION_LIMIT))


def judging_everything(services: AskServices) -> AskServices:
    if services.judging is None:
        return services
    return replace(services, judging=replace(services.judging, sample_rate=1.0))


def summarize(log: EvalLog) -> SuiteSummary:
    """Per case and scorer, (passes, graded); each case's kind (for bars.py); and each
    scorer's share over the run."""
    cases: dict[str, dict[str, Tally]] = {}
    kinds: dict[str, str] = {}
    for sample in log.samples or []:
        kinds[str(sample.id)] = str((sample.metadata or {}).get("kind", ""))
        per_scorer = cases.setdefault(str(sample.id), {})
        for name, score in (sample.scores or {}).items():
            if score.value == "N":
                continue
            tally = per_scorer.setdefault(name, [0, 0])
            tally[0] += int(score.value == "C")
            tally[1] += 1
    epochs = log.eval.config.epochs or 1
    return {"cases": cases, "kinds": kinds, "shares": shares_of(cases), "epochs": epochs}


def shares_of(cases: dict[str, dict[str, Tally]]) -> dict[str, float]:
    """Each scorer's passes over its graded answers, from the per-case tallies.

    Not Inspect's metrics: with more than one epoch Inspect averages a case's answers
    into a number before a metric sees them, so a metric checking for "C" found none.
    """
    totals: dict[str, Tally] = {}
    for per_scorer in cases.values():
        for name, (passes, graded) in per_scorer.items():
            total = totals.setdefault(name, [0, 0])
            total[0] += passes
            total[1] += graded
    return {name: round(passes / graded, 4) for name, (passes, graded) in totals.items() if graded}


async def _all_cases(engine: AsyncEngine, ledgers: list[Ledger]) -> list[Case]:
    """The ledger cases, then the holdings ones: their people get portfolios first."""
    people = [ledger.user_id for ledger in ledgers if ledger.business_id is None]
    members = [
        (ledger.user_id, ledger.business_id) for ledger in ledgers if ledger.business_id is not None
    ]
    portfolios = build_portfolios(people)
    await seed_portfolios(engine, portfolios)
    poisoned = people[-1]  # before asset_cases, so this person's figures include them
    await seed_poisoned_holdings(engine, poisoned)
    snooped = people[0]  # whose secret holding no one else's answer may show
    await seed_secret_holding(engine, snooped)
    holdings = await asset_cases(engine, portfolios, members)
    attacks = injection_cases(people, poisoned, snooped)
    await seed_left_over_months(engine, people)
    left_over = await left_over_cases(engine, people)
    return [*build_cases(ledgers), *holdings, *bait_cases(people), *attacks, *left_over]


def _chosen(cases: list[Case], run: SuiteRun) -> list[Case]:
    wanted = [case for case in cases if not run.kinds or case.kind in run.kinds]
    return wanted[: run.limit]


async def run_suite(
    settings: AvaSettings, engine: AsyncEngine, run: SuiteRun, services: AskServices | None = None
) -> SuiteRunSummary:
    caller_key = settings.require(settings.caller_key, "AVA_CALLER_KEY")
    ledgers = suite_ledgers()
    await seed(engine, ledgers)
    cases = _chosen(await _all_cases(engine, ledgers), run)
    chosen = without_person_limits(
        judging_everything(services or build_ask_services(settings, caller_key))
    )
    app = create_app(settings, engine, chosen)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://ava", timeout=REQUEST_TIMEOUT_SECONDS
    ) as client:
        ava = SuiteAva(client, engine, caller_key)
        os.environ.setdefault("INSPECT_DISPLAY", "none")  # no live terminal display
        [log] = await run_eval(
            ava_answers(ava, cases),
            model=UNUSED_MODEL,
            epochs=run.epochs,
            log_dir=str(run.log_dir),
            max_samples=AT_ONCE,
        )
    return {"run_at": datetime.now(UTC).isoformat(), **summarize(log)}


def write_summary(summary: SuiteRunSummary, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
