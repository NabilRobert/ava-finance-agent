"""The values of the placeholders in the plan answers (D147): every number, day and name a
line holds comes from here, never typed into its text (bot/plan_answer_texts/).

Each value is read from the one place that holds it: the catalog and Ava's own constants
for the rules, the person's plan and request as Ava answers them for their own state, and
the chat for its words ("/web" on Telegram, "web" on WhatsApp). A value that a state hasn't
got (no request, no end day) is left out, so a line that needs it fails its test rather
than reading "None" to someone.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from ava.agreement import REQUIRED_VERSION
from ava.deletion.owners import GRACE_PERIOD as UNDO_PERIOD
from ava.parsing.plan_words import PLAN_WORDS, RENEW_WORDS
from ava.payments.kept_payments import RECORD_RETENTION
from ava.payments.periods import WAIT_FOR_THE_CODE
from ava.payments.proof_files import PROOF_RETENTION
from ava.payments.requests import MAX_PROOFS_PER_TRY
from ava.plans.catalog import (
    MONEY_BACK_WORKING_DAYS,
    PLANS,
    SIGN_UP_MONTHS,
    PlanName,
    price_of,
    questions_a_day_after,
)
from ava.plans.plan_on import GRACE
from ava.plans.reminders import ENDS_SOON_DAYS, OWED_FROM
from ava.plans.unpaid import FROZEN_FOR
from ava.signin.web_signin import SIGNIN_LIFETIME
from ava_client.payments import MyPlanRequestJson, PlanJson, PlanRequestJson
from bot.language import Language
from bot.plan_lines import check_days, on_deletion_day, written_day
from bot.plan_texts import PlanTexts
from bot.replies import money

DAYS_IN_A_YEAR: Final = 365  # for the kept-for times, said in whole years
SECONDS_IN_A_MINUTE: Final = 60


@dataclass(frozen=True)
class ChatWords:
    """What the chat calls its own commands, as each chat writes them."""

    web: str  # "/web" on Telegram, "web" on WhatsApp
    report: str  # "/lapor" or "lapor"
    delete: str
    undo: str


@dataclass(frozen=True)
class AnswerFacts:
    """What the answer is about: the person's plan, their request, and the question."""

    language: Language
    plan: PlanJson
    mine: MyPlanRequestJson
    words: ChatWords
    texts: PlanTexts
    months: int | None  # the length asked about; None: none was said


def placeholder_values(facts: AnswerFacts) -> dict[str, str]:
    values = _rule_values(facts.language)
    values |= _plan_values(facts)
    values |= _request_values(facts.mine["request"], facts.language)
    values |= _chat_values(facts)
    values |= facts.texts.names
    return values


def _rule_values(language: Language) -> dict[str, str]:
    """The catalog's and Ava's rules, the same for everyone."""
    pribadi = PLANS[PlanName.PRIBADI]
    return {
        "monthly": money(pribadi.price_minor, pribadi.currency),
        "pribadi_questions": str(pribadi.ai_questions),
        "pribadi_per_day": str(pribadi.ai_questions_per_day),
        "pribadi_receipts": str(pribadi.receipts_per_month),
        "after_month": str(questions_a_day_after(pribadi)),
        "grace_days": str(GRACE.days),
        "frozen_days": str(FROZEN_FOR.days),
        "wait_days": str(WAIT_FOR_THE_CODE.days),
        "proofs_per_try": str(MAX_PROOFS_PER_TRY),
        "check_days": check_days(language),
        "days": str(MONEY_BACK_WORKING_DAYS),
        "money_back_days": str(MONEY_BACK_WORKING_DAYS),
        "proof_kept": str(PROOF_RETENTION.days // DAYS_IN_A_YEAR),
        "record_years": str(RECORD_RETENTION.days // DAYS_IN_A_YEAR),
        "undo_days": str(UNDO_PERIOD.days),
        "link_minutes": str(int(SIGNIN_LIFETIME.total_seconds()) // SECONDS_IN_A_MINUTE),
        "reminder_days": str(ENDS_SOON_DAYS),
        "reminder_hour": OWED_FROM.strftime("%H.%M" if language == "id" else "%H:%M"),
        "agreement_version": str(REQUIRED_VERSION),
        "plan_word": PLAN_WORDS[language][0],
        "renew_word": RENEW_WORDS[language],
    }


def _plan_values(facts: AnswerFacts) -> dict[str, str]:
    plan, language = facts.plan, facts.language
    values = {
        "questions_left": str(plan["questions_today"]["left"]),
        "questions_used": str(plan["questions_today"]["used"]),
        "zone": plan["time_zone"],
    }
    if plan["ends_on"] is not None:
        ended = date.fromisoformat(plan["ends_on"])
        values["day"] = written_day(plan["ends_on"], language)
        values["grace_end"] = written_day((ended + GRACE).isoformat(), language)
        values |= _paid_days(plan["free_month_ends_on"], plan["ends_on"], language)
    if plan["frozen_on"] is not None:
        values["frozen_on"] = written_day(plan["frozen_on"], language)
    if plan["deleted_on"] is not None:
        values["deleted_on"] = written_day(plan["deleted_on"], language)
    values["on_deletion_day"] = on_deletion_day(plan["deleted_on"], language)
    choices = facts.mine["choices"]
    if choices:
        values["next_day"] = written_day(choices[0]["first_day"], language)
    if facts.months is not None:
        pribadi = PLANS[PlanName.PRIBADI]
        values["months"] = str(facts.months)
        values["amount"] = money(price_of(pribadi, facts.months), pribadi.currency)
    return values


def _paid_days(free_until: str | None, ends_on: str, language: Language) -> dict[str, str]:
    """The paid days after the free month, whatever became of the newest request; none when
    the free month's last day (`free_until`, None for a test user) is not known."""
    if free_until is None:
        return {}
    first_day = (date.fromisoformat(free_until) + timedelta(days=1)).isoformat()
    return {
        "first_day": written_day(first_day, language),
        "last_day": written_day(ends_on, language),
    }


def _request_values(request: PlanRequestJson | None, language: Language) -> dict[str, str]:
    """The open request's own numbers, which win over the question's: what was signed up for."""
    if request is None:
        return {}
    values = {
        "months": str(request["months"]),
        "amount": money(request["amount_minor"], request["currency"]),
        "proofs_left": str(request["proofs_left"]),
    }
    optional = {
        "starts_by": request["starts_by"],
        "first_day": request["first_day"],
        "last_day": request["active_until"],
        "returned_day": None if request["returned_at"] is None else request["returned_at"][:10],
    }
    for name, day in optional.items():
        if day is not None:
            values[name] = written_day(day, language)
    if request["reject_reason"] is not None:
        values["reason"] = request["reject_reason"]
    return values


def _chat_values(facts: AnswerFacts) -> dict[str, str]:
    words = facts.words
    values = {
        "web": words.web,
        "report": words.report,
        "delete_word": words.delete,
        "undo_word": words.undo,
        "lengths": lengths_text(facts.texts),
    }
    contact = facts.mine["operator_contact"]
    if contact is not None:
        values["contact"] = contact
    operator = facts.mine["operator_name"]
    if operator is not None:
        values["operator"] = operator
    return values


def lengths_text(texts: PlanTexts) -> str:
    """ "1, 3, 6 atau 12": the lengths sold, joined as the language writes a list."""
    names = [str(months) for months in SIGN_UP_MONTHS]
    return texts.format.list_comma.join(names[:-1]) + texts.format.list_or + names[-1]
