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
    receipts_per_month: int  # receipt photos and files, per calendar month
    # Of today's budget slice, what one person's model calls may spend (limits/budget.py).
    fair_share: float


PLAN_CURRENCY: Final = "IDR"
# The lengths a paid plan is sold in, in months. Few, so a payment is easy to check.
SIGN_UP_MONTHS: Final = (1, 3, 6, 12)
# Money is returned within this many working days of the operator agreeing (D146, v11).
MONEY_BACK_WORKING_DAYS: Final = 7
# A proof is usually checked within this many working days, the first to the last (v11).
PAYMENT_CHECK_WORKING_DAYS: Final = (1, 2)
PLANS: Final[dict[PlanName, Plan]] = {
    PlanName.GRATIS: Plan(
        name=PlanName.GRATIS,
        price_minor=0,
        currency=PLAN_CURRENCY,
        ai_questions=3,
        question_window="day",
        ai_questions_per_day=3,
        receipts_per_month=10,
        fair_share=0.25,  # the quarter everyone had before plans (D65)
    ),
    PlanName.PRIBADI: Plan(
        name=PlanName.PRIBADI,
        price_minor=40_000,
        currency=PLAN_CURRENCY,
        ai_questions=300,
        question_window="month",
        ai_questions_per_day=30,  # the old daily 30, now on model answers only
        receipts_per_month=100,
        fair_share=0.5,
    ),
}


def price_of(plan: Plan, months: int) -> int:
    """What `months` months cost, in the currency's smallest unit. Longer is no cheaper."""
    return plan.price_minor * months


def questions_a_day_after(plan: Plan) -> int:
    """Once a month's questions are used: as many a day as Gratis has, until the month
    starts again, so paying never gives less (bug 164). A day's window has no "after"."""
    if plan.question_window == "day":
        return 0
    return PLANS[PlanName.GRATIS].ai_questions
