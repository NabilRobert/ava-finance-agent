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
    receipts_per_month: int  # receipt photos and files, per calendar month
    members: int  # people who share the plan; 1 for both today


PLAN_CURRENCY: Final = "IDR"
PLANS: Final[dict[PlanName, Plan]] = {
    PlanName.GRATIS: Plan(PlanName.GRATIS, 0, PLAN_CURRENCY, 3, "day", 10, 1),
    PlanName.PRIBADI: Plan(PlanName.PRIBADI, 40_000, PLAN_CURRENCY, 300, "month", 100, 1),
}
