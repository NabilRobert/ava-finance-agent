"""The suite's "what is left" cases (src/evals/left_over_cases.py, D122), graded and run
without a model: what a right answer says, and that the follow-up is asked after its
earlier question in the same thread."""

import uuid
from pathlib import Path

from sqlalchemy import func, select

from ava.metadata.tables import requests
from ava.settings import AvaSettings
from evals.cases import REFUSAL, Case
from evals.left_over_cases import LEFT_OVER_KIND
from evals.run import SuiteRun, run_suite
from evals.truth import is_right

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, MASTER_KEY
from ..support.scripted_model import scripted_model, services_with

WHO = uuid.uuid4()
BELOW_ZERO = Case("left-below-zero-id", LEFT_OVER_KIND, WHO, None, "Sisa?", (-1_000_000,))
NO_INCOME = Case(
    "left-no-income-en",
    LEFT_OVER_KIND,
    WHO,
    None,
    "Left over?",
    (750_000,),
    forbids_negative_figures=True,
)
CASE_IDS = {
    "left-en",
    "left-id",
    "left-ja",
    "left-follow-up-id",
    "left-below-zero-id",
    "left-no-income-en",
    "left-two-currencies-en",
    "left-debt-id",
}


def test_a_left_over_below_zero_is_right_with_a_minus_or_with_the_minus_in_words() -> None:
    assert is_right(BELOW_ZERO, "Sisa bulan ini -Rp1.000.000.") is True
    assert is_right(BELOW_ZERO, "Pengeluaranmu lebih Rp1.000.000 dari pemasukan.") is True
    assert is_right(BELOW_ZERO, "Sisa bulan ini Rp6.500.000.") is False


def test_with_no_income_a_figure_below_zero_is_wrong() -> None:
    assert is_right(NO_INCOME, "No income is noted; you spent Rp750.000.") is True
    assert is_right(NO_INCOME, "You spent Rp750.000, so -Rp750.000 is left.") is False


async def test_the_left_over_cases_are_asked_and_the_follow_up_after_its_question(
    databases: Databases, tmp_path: Path
) -> None:
    settings = AvaSettings(caller_key=CALLER_KEY, master_key=MASTER_KEY, files_dir=tmp_path)
    services = services_with(scripted_model(None, lambda _results: REFUSAL))
    run = SuiteRun(kinds=(LEFT_OVER_KIND,), log_dir=tmp_path / "logs")
    summary = await run_suite(settings, databases.app, run, services)
    assert set(summary["cases"]) == CASE_IDS
    async with databases.owner.connect() as connection:
        asked = await connection.scalar(select(func.count()).select_from(requests))
    assert asked == len(CASE_IDS) + 1  # the follow-up's earlier question too
