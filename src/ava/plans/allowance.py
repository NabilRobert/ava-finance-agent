"""How many more questions a model may answer for a person today (D129), from what they
have used. One function, so the plan check and the Paket page never disagree.

- Gratis: 3 a day.
- Pribadi: 300 a month, at most 30 a day. Once the 300 are used, 3 a day until the month
  starts again, Gratis's number read from its own entry; the day that crosses 300 gives no
  extra (bug 164).
"""

from dataclasses import dataclass
from datetime import date, timedelta

from ava.metadata.vocabulary import RefusalReason
from ava.plans.catalog import Plan, questions_a_day_after


@dataclass(frozen=True)
class QuestionCounts:
    in_window: int  # over the plan's window: today on Gratis, this month on Pribadi
    today: int  # since the person's own midnight


@dataclass(frozen=True)
class Allowance:
    left_today: int
    # What a refusal says when nothing is left: the plan's questions are used, or the day's
    # ceiling within them is.
    refusal: RefusalReason
    back_on: date  # when more come: tomorrow, whichever limit it is


def allowance_today(plan: Plan, counts: QuestionCounts, today: date) -> Allowance:
    tomorrow = today + timedelta(days=1)
    if plan.question_window == "day":
        left = plan.ai_questions - counts.today
        return Allowance(max(left, 0), RefusalReason.QUESTION_LIMIT, tomorrow)
    left_in_window = plan.ai_questions - counts.in_window
    if left_in_window > 0:
        left_today = plan.ai_questions_per_day - counts.today
        if left_today < left_in_window:  # the day's ceiling is the nearer one
            return Allowance(max(left_today, 0), RefusalReason.DAILY_LIMIT, tomorrow)
        return Allowance(left_in_window, RefusalReason.QUESTION_LIMIT, tomorrow)
    used_before_today = counts.in_window - counts.today
    if used_before_today < plan.ai_questions:  # today crossed the window's number
        return Allowance(0, RefusalReason.QUESTION_LIMIT, tomorrow)
    left_after = questions_a_day_after(plan) - counts.today
    return Allowance(max(left_after, 0), RefusalReason.QUESTION_LIMIT, tomorrow)
