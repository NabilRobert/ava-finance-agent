"""One answer per plan question (D147), for both chats: parsing/plan_questions.py reads the
topic, this picks the answer for the person's plan and any open request. None while plans
are off, and the message goes on as on any other day.

While a request is open, renewing, signing up, paying, the check and the code all answer
with that request's next step, as "paket" does. Each chat says that step in its own way
(Telegram names no amount or code, D140), and says how to pay in its own way too.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

from ava.parsing.plan_questions import PlanQuestion, PlanTopic
from ava.payments.vocabulary import UNPAID_STATES  # proof_sent too: it can still be cancelled
from ava.plans.catalog import MONEY_BACK_WORKING_DAYS, PLANS, SIGN_UP_MONTHS, PlanName, price_of
from ava_client.payments import MyPlanRequestJson, PlanJson, PlanRequestJson
from bot.plan_chat import OPEN_STATES, NextStep, PlanChat, plan_status, way_to_pribadi
from bot.plan_question_lines import PLAN_QUESTION_LINES, PlanQuestionLines
from bot.replies import money

# The topics an open request answers with its next step.
FOLLOWS_THE_REQUEST: Final = frozenset(
    {
        PlanTopic.RENEW,
        PlanTopic.SIGN_UP,
        PlanTopic.HOW_TO_PAY,
        PlanTopic.PAYMENT_CHECK,
        PlanTopic.CODE,
    }
)


@dataclass(frozen=True)
class AnswerRules:
    """What one chat may say."""

    step: NextStep  # an open request's next step, as this chat words it
    may_name_prices: bool  # False on Telegram: prices and amounts are on the web (D140)
    report_word: str  # how this chat reaches /lapor
    # Telegram's way to pay elsewhere (the web, or WhatsApp); None: say how_to_pay
    pay_elsewhere: Callable[[], Awaitable[str]] | None = None


@dataclass(frozen=True)
class Asked:
    chat: PlanChat
    question: PlanQuestion
    rules: AnswerRules
    plan: PlanJson
    mine: MyPlanRequestJson

    @property
    def lines(self) -> PlanQuestionLines:
        return PLAN_QUESTION_LINES[self.chat.language]


async def answer_plan_question(
    chat: PlanChat, question: PlanQuestion, rules: AnswerRules
) -> list[str] | None:
    """The answer to `question`; None while plans are off."""
    if question.topic is PlanTopic.STATUS:
        return await plan_status(chat, rules.step)
    plan = await chat.payments.plan(chat.user_id)
    mine = await chat.payments.mine(chat.user_id)
    if plan is None or mine is None:
        return None
    asked = Asked(chat, question, rules, plan, mine)
    request = _open_request(mine)
    if request is not None and question.topic in FOLLOWS_THE_REQUEST:
        return rules.step(chat, request)
    if question.topic is PlanTopic.HOW_TO_PAY and rules.pay_elsewhere is not None:
        return [await rules.pay_elsewhere()]
    return [_ANSWERS[question.topic](asked)]


def _open_request(mine: MyPlanRequestJson) -> PlanRequestJson | None:
    request = mine["request"]
    return request if request is not None and request["state"] in OPEN_STATES else None


def _way(asked: Asked) -> str:
    return way_to_pribadi(asked.chat, asked.plan, asked.mine)


def _price(asked: Asked) -> str:
    lines, months = asked.lines, asked.question.months
    if not asked.rules.may_name_prices:
        return lines.prices_on_web.format(web=asked.chat.web_word)
    pribadi = PLANS[PlanName.PRIBADI]
    monthly = money(pribadi.price_minor, pribadi.currency)
    lengths = _lengths(lines)
    if months is None:
        return lines.prices.format(monthly=monthly, lengths=lengths)
    if months not in SIGN_UP_MONTHS:
        return lines.not_sold.format(months=months, lengths=lengths, monthly=monthly)
    return lines.price_for.format(months=months, amount=money(price_of(pribadi, months)))


def _lengths(lines: PlanQuestionLines) -> str:
    """ "1, 3, 6 atau 12", from the catalog."""
    written = [str(months) for months in SIGN_UP_MONTHS]
    return f"{lines.comma.join(written[:-1])}{lines.or_word}{written[-1]}"


def _how_to_pay(asked: Asked) -> str:
    if not asked.mine["can_pay"]:
        return asked.chat.lines.not_open_yet
    return asked.lines.how_to_pay.format(web=asked.chat.web_word)


def _money_back(asked: Asked) -> str:
    lines, contact = asked.lines, asked.mine["operator_contact"]
    reach = (
        lines.contact.format(contact=contact)
        if contact
        else lines.contact_by_report.format(report=asked.rules.report_word)
    )
    return f"{lines.money_back.format(days=MONEY_BACK_WORKING_DAYS)}\n{reach}"


def _stop(asked: Asked) -> str:
    lines, request = asked.lines, _open_request(asked.mine)
    if request is not None and request["state"] in UNPAID_STATES:
        return lines.stop_waiting.format(web=asked.chat.web_word)
    if asked.plan["plan"] == PlanName.GRATIS:
        return lines.stop_gratis
    return lines.stop_paid.format(day=asked.chat.day(asked.plan["ends_on"]))


_ANSWERS: Final[dict[PlanTopic, Callable[[Asked], str]]] = {
    PlanTopic.RENEW: _way,
    PlanTopic.SIGN_UP: _way,
    PlanTopic.PRICE: _price,
    PlanTopic.HOW_TO_PAY: _how_to_pay,
    PlanTopic.PAYMENT_CHECK: lambda asked: asked.lines.nothing_to_check,
    PlanTopic.CODE: lambda asked: asked.lines.code_after_approval,
    PlanTopic.MONEY_BACK: _money_back,
    PlanTopic.STOP: _stop,
}
