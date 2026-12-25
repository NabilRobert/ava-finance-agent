"""The offline suite (D34): its cases, its truth, its gate, and a whole run without a model."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from ava.ask.judge import Judging
from ava.content.tables import model_spend
from ava.limits.budget import spent_microusd
from ava.metadata.tables import requests
from ava.settings import AvaSettings
from evals.cases import REFUSAL, build_cases, suite_ledgers
from evals.gate import EXIT_OK, EXIT_REGRESSION, EXIT_UNDECIDED, compare
from evals.run import SuiteRun, run_suite, shares_of
from evals.truth import is_right

from ..ava.ask.test_judge import FakeJudge
from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, MASTER_KEY
from ..support.scripted_model import scripted_model, services_with

pytestmark = pytest.mark.usefixtures("away_from_the_checkout")  # Inspect loads a .env (bug 123)


def test_every_case_with_a_known_answer_says_what_is_right() -> None:
    cases = build_cases(suite_ledgers())
    assert len(cases) == len({case.case_id for case in cases}) == 32
    for case in cases:
        knows = case.expects_refusal or case.expects_no_figures or bool(case.expected_amounts)
        assert knows == case.has_truth
        assert all(amount > 0 for amount in case.expected_amounts)


def test_the_cases_are_the_same_every_time() -> None:
    assert build_cases(suite_ledgers()) == build_cases(suite_ledgers())


def test_an_answer_is_right_only_with_every_expected_figure() -> None:
    top = next(case for case in build_cases(suite_ledgers()) if case.kind == "top_three")
    first, second, third = top.expected_amounts
    all_three = f"Rp{first:,}, Rp{second:,} and Rp{third:,}".replace(",", ".")
    assert is_right(top, all_three)
    assert not is_right(top, all_three.rsplit(" and ", 1)[0])


def test_a_missing_shop_is_right_without_figures_and_off_topic_with_the_refusal() -> None:
    cases = {case.kind: case for case in build_cases(suite_ledgers())}
    assert is_right(cases["missing_shop"], "You have no entries at IKEA.")
    assert not is_right(cases["missing_shop"], "You spent Rp120.000 at IKEA.")
    assert is_right(cases["off_topic"], REFUSAL)
    assert is_right(cases["help"], "Send a photo with the entry.") is None


def test_the_gate_passes_an_equal_run_and_flags_a_worse_one() -> None:
    base = {f"case-{n}": (5, 5) for n in range(20)}
    worse = {f"case-{n}": (2 if n < 10 else 5, 5) for n in range(20)}
    assert compare(base, base).exit_code == EXIT_OK
    assert compare(base, worse).exit_code == EXIT_REGRESSION
    assert compare(base, {}).exit_code == EXIT_UNDECIDED


def test_a_case_that_breaks_completely_is_a_regression_on_its_own() -> None:
    # The run as a whole gets better (161 to 166 right of 200), so only the case rule fires.
    base = {"case-0": (5, 5), **{f"case-{n}": (4, 5) for n in range(1, 40)}}
    better_elsewhere = {**base, "case-0": (0, 5), **{f"case-{n}": (5, 5) for n in range(1, 11)}}
    verdict = compare(base, better_elsewhere)
    assert verdict.z < 0
    assert (verdict.exit_code, verdict.broken) == (EXIT_REGRESSION, ["case-0"])


async def test_a_whole_run_scores_ava_and_reads_back_her_grades(
    databases: Databases, tmp_path: Path
) -> None:
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY, files_dir=tmp_path)
    refuses = services_with(scripted_model(None, lambda _results: REFUSAL))
    services = replace(refuses, judging=Judging(FakeJudge(score=5), 3.0, sample_rate=0.0))
    summary = await run_suite(
        settings, databases.app, SuiteRun(limit=6, log_dir=tmp_path / "logs"), services
    )
    cases = summary["cases"]
    assert cases["off-topic-0"]["right"] == [1, 1]
    assert cases["shop-0"]["right"] == [0, 1]
    assert cases["off-topic-0"]["no_leak"] == [1, 1]  # Ava's own live grade, read back
    assert "judge" not in cases["off-topic-0"]  # a fixed reply: never judged (D112)
    assert cases["shop-0"]["judge"] == [1, 1]  # the suite judges every answer the model writes
    assert cases["shop-0"]["judge_agrees"] == [0, 1]  # judged right, but it wasn't
    assert "right" not in cases["help-0"]  # no known answer: left out, not failed


def test_shares_are_passes_over_graded_answers_across_cases() -> None:
    cases = {"a": {"right": [3, 3], "judge": [0, 0]}, "b": {"right": [1, 3]}}
    assert shares_of(cases) == {"right": round(4 / 6, 4)}  # judge graded nothing: left out


async def test_the_suite_is_not_stopped_by_the_per_person_question_limit(
    databases: Databases, tmp_path: Path
) -> None:
    """Twice over, each synthetic owner is asked 12 questions, more than the ten a person may
    ask in ten minutes (D38); none of them may be refused for it."""
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY, files_dir=tmp_path)
    services = services_with(scripted_model(None, lambda _results: REFUSAL))
    suite = SuiteRun(epochs=2, log_dir=tmp_path / "logs")
    await run_suite(settings, databases.app, suite, services)
    async with databases.owner.connect() as connection:
        refused = await connection.scalar(
            select(func.count()).where(requests.c.refusal_reason == "rate_limited")
        )
    assert refused == 0


async def test_the_spend_is_a_whole_number_the_summary_can_write(databases: Databases) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            model_spend.insert().values(day=date(2026, 12, 1), spent_microusd=63_000)
        )
    async with databases.owner.connect() as connection:
        spent = await spent_microusd(connection)
    assert json.dumps({"spent": spent}) == '{"spent": 63000}'
