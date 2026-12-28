"""Every plan and its numbers, in one place (D129). The API reads them from here, so no
page or chat types a price or a limit of its own.

Usaha (D129) is not here yet: it stays hidden until it is built.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal


class PlanName(StrEnum):
    GRATIS = "gratis"
    PRIBADI = "pribadi"


# How the AI questions are counted: from the person's own midnight, or over the calendar
# month in their own zone.
type QuestionWindow = Literal["day", "month"]


@dataclass(frozen=True)
class Plan:
    name: PlanName
    price_minor: int  # a month, in the currency's smallest unit: whole rupiah
    currency: str
    ai_questions: int  # questions a model answers, per question_window
    question_window: QuestionWindow
    ai_questions_per_day: int  # within those, at most this many a day
    # Once the window's are used, this many a day until it starts again (bug 164); only a
    # month's window has a "after", so Gratis's is never read.
    ai_questions_a_day_after: int
    receipts_per_month: int  # receipt photos and files, per calendar month
    members: int  # people who share the plan; 1 for both today
    # Of today's budget slice, what one person's model calls may spend (limits/budget.py).
    fair_share: float


PLAN_CURRENCY: Final = "IDR"
PLANS: Final[dict[PlanName, Plan]] = {
    PlanName.GRATIS: Plan(
        name=PlanName.GRATIS,
        price_minor=0,
        currency=PLAN_CURRENCY,
        ai_questions=3,
        question_window="day",
        ai_questions_per_day=3,
        ai_questions_a_day_after=0,
        receipts_per_month=10,
        members=1,
        fair_share=0.25,  # the quarter everyone had before plans (D65)
    ),
    PlanName.PRIBADI: Plan(
        name=PlanName.PRIBADI,
        price_minor=40_000,
        currency=PLAN_CURRENCY,
        ai_questions=300,
        question_window="month",
        ai_questions_per_day=30,  # the old daily 30, now on model answers only
        ai_questions_a_day_after=3,  # as Gratis has, so paying never gives less
        receipts_per_month=100,
        members=1,
        fair_share=0.5,
    ),
}
