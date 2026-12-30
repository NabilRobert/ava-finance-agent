"""How many questions a model may still answer today (src/ava/plans/allowance.py, D129):
a plan counted by the day, Pribadi's 30 a day within 300 a month, and Pribadi's 3 a day once
the 300 are used, but not on the day that crossed them (bug 164)."""

from dataclasses import replace
from datetime import date

import pytest

from ava.metadata.vocabulary import RefusalReason
from ava.plans.allowance import Allowance, QuestionCounts, allowance_today
from ava.plans.catalog import PLANS, PlanName

PRIBADI = PLANS[PlanName.PRIBADI]
# No plan is counted by the day since D160 took Gratis away; the rule stays for one that is.
THREE_A_DAY = replace(
    PRIBADI,
    question_window="day",
    ai_questions=3,
    ai_questions_per_day=3,
    ai_questions_a_day_after=0,
)
TODAY, TOMORROW = date(2027, 3, 20), date(2027, 3, 21)


@pytest.mark.parametrize(
    ("today_used", "left", "refusal"),
    [(2, 1, RefusalReason.QUESTION_LIMIT), (3, 0, RefusalReason.QUESTION_LIMIT)],
)
def test_a_plan_counted_by_the_day_has_its_number_a_day(
    today_used: int, left: int, refusal: RefusalReason
) -> None:
    counts = QuestionCounts(in_window=today_used, today=today_used)
    assert allowance_today(THREE_A_DAY, counts, TODAY) == Allowance(left, refusal, TOMORROW)


@pytest.mark.parametrize(("today_used", "left"), [(29, 1), (30, 0)])
def test_pribadi_has_thirty_a_day_within_its_month(today_used: int, left: int) -> None:
    counts = QuestionCounts(in_window=100, today=today_used)
    allowed = allowance_today(PRIBADI, counts, TODAY)
    assert allowed == Allowance(left, RefusalReason.DAILY_LIMIT, TOMORROW)


def test_pribadi_near_its_300_has_only_what_is_left_of_the_month() -> None:
    counts = QuestionCounts(in_window=298, today=5)
    allowed = allowance_today(PRIBADI, counts, TODAY)
    assert allowed == Allowance(2, RefusalReason.QUESTION_LIMIT, TOMORROW)


def test_the_day_that_crosses_300_gives_no_extra() -> None:
    counts = QuestionCounts(in_window=300, today=1)  # 299 before today, the 300th today
    allowed = allowance_today(PRIBADI, counts, TODAY)
    assert allowed == Allowance(0, RefusalReason.QUESTION_LIMIT, TOMORROW)


@pytest.mark.parametrize(("today_used", "left"), [(0, 3), (2, 1), (3, 0)])
def test_after_its_300_pribadi_has_three_a_day(today_used: int, left: int) -> None:
    counts = QuestionCounts(in_window=300 + today_used, today=today_used)  # 300 before today
    allowed = allowance_today(PRIBADI, counts, TODAY)
    assert allowed == Allowance(left, RefusalReason.QUESTION_LIMIT, TOMORROW)


def test_on_the_month_s_last_day_more_come_on_the_first() -> None:
    counts = QuestionCounts(in_window=303, today=3)
    assert allowance_today(PRIBADI, counts, date(2027, 3, 31)).back_on == date(2027, 4, 1)
