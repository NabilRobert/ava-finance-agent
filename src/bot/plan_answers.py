"""The fixed answers to plan messages (D147), for both chats: parsing/plan_questions.py reads
what is asked, this picks each line for the person's state and the chat, from the wording in
bot/plan_answer_texts/ with its numbers from bot/plan_answer_values.py. None while plans are
off, and the message goes on as on any other day.

A topic asked in general gets its general case's line and one pointer to the rest; a case
asked gets its own line, and two cases both. While a request is open, renewing, signing up,
paying, the check and the code answer with that request's next step, as "paket" does, and
each chat says that step and how to pay in its own way (Telegram names no amount or code,
D140).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import cache
from typing import Final

from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic
from ava.plans.catalog import SIGN_UP_MONTHS
from ava_client.payments import MyPlanRequestJson, PlanJson, PlanRequestJson
from bot.language import Language
from bot.plan_answer_values import AnswerFacts, ChatWords, placeholder_values
from bot.plan_chat import (
    OPEN_STATES,
    NextStep,
    PlanChat,
    opened_text,
    plan_status,
    way_to_pribadi,
)
from bot.plan_standing import do_paid_days_follow, is_frozen_for_not_paying, is_open_by_approval
from bot.plan_texts import Channel, MenuTexts, PlanState, PlanTexts, TopicTexts, load_texts

# The topics an open request answers with its next step, when asked in general.
FOLLOWS_THE_REQUEST: Final = frozenset(
    {
        PlanTopic.RENEW,
        PlanTopic.SIGN_UP,
        PlanTopic.HOW_TO_PAY,
        PlanTopic.PAYMENT_CHECK,
        PlanTopic.CODE,
        PlanTopic.REJECTED,
    }
)
# The topics asked in general that the way to Pribadi answers when no request is open.
WAY_TO_PRIBADI: Final = frozenset({PlanTopic.SIGN_UP, PlanTopic.RENEW})
# Named lines a case may have beside its states (bot/plan_answer_texts/__init__.py).
WITH_LENGTH: Final = "with_length"  # price/per_length with a length said that is sold
NO_CONTACT: Final = "no_contact"  # a line naming the operator's contact, when none is set
UNDONE: Final = "undone"  # the newest approval was taken back
NOT_OPEN: Final = "not_open"  # the server takes no payments yet
# A case a topic may have for a length it says that is not sold (price: "5 bulan").
NOT_SOLD: Final = "not_sold"


@dataclass(frozen=True)
class AnswerRules:
    """What one chat may say, and how it says its own words."""

    step: NextStep  # an open request's next step, as this chat words it
    channel: Channel  # Telegram names no price, amount or code (D140)
    words: ChatWords
    # Telegram's way to pay elsewhere (the web, or WhatsApp); None: say how_to_pay
    pay_elsewhere: Callable[[], Awaitable[str]] | None = None


@dataclass(frozen=True)
class PlanReply:
    """What to send: the lines, then the menu when it was the answer (the chat shows it as
    numbers or buttons)."""

    lines: list[str]
    menu: MenuTexts | None = None


@cache
def texts_for(language: Language) -> PlanTexts:
    return load_texts(language)


async def answer_plan_message(
    chat: PlanChat, message: PlanMessage, rules: AnswerRules
) -> PlanReply | None:
    """The answer to `message`; None while plans are off."""
    if message.is_menu:
        return await _menu(chat)
    lines: list[str] = []
    for question in message.questions:
        answered = await answer_plan_question(chat, question, rules)
        if answered is None:
            return None
        lines += answered
    return PlanReply(lines)


async def answer_plan_question(
    chat: PlanChat, question: PlanQuestion, rules: AnswerRules
) -> list[str] | None:
    """The lines answering one question; None while plans are off."""
    if question.topic is PlanTopic.STATUS and not question.details:
        return await plan_status(chat, rules.step)
    plan = await chat.payments.plan(chat.user_id)
    mine = await chat.payments.mine(chat.user_id)
    if plan is None or mine is None:
        return None
    request = _open_request(mine)
    existing = await _existing_answer(chat, question, rules, (plan, mine, request))
    if existing is not None:
        return existing
    texts = texts_for(chat.language)
    facts = AnswerFacts(chat.language, plan, mine, rules.words, texts, question.months)
    return _lines(question, facts, rules.channel, _states(plan, mine))


async def _existing_answer(
    chat: PlanChat,
    question: PlanQuestion,
    rules: AnswerRules,
    known: tuple[PlanJson, MyPlanRequestJson, PlanRequestJson | None],
) -> list[str] | None:
    """The lines the chats already say, which a general question gets as they are: an open
    request's next step, the way to Pribadi (with its email and username steps), and
    Telegram's way to pay elsewhere. None: the topic's own lines answer."""
    if question.details:
        return None
    plan, mine, request = known
    from_the_plan = _from_the_plan(chat, question.topic, plan, request)
    if from_the_plan is not None:
        return [from_the_plan]
    if request is not None and question.topic in FOLLOWS_THE_REQUEST:
        return rules.step(chat, request)
    asks_the_way = question.topic in WAY_TO_PRIBADI and question.months is None
    if request is None and asks_the_way and not plan["is_test_user"]:
        return [way_to_pribadi(chat, plan, mine)]
    if question.topic is PlanTopic.HOW_TO_PAY and rules.pay_elsewhere is not None:
        return [await rules.pay_elsewhere()]
    return None


def _from_the_plan(
    chat: PlanChat, topic: PlanTopic, plan: PlanJson, request: PlanRequestJson | None
) -> str | None:
    """What the plan itself already answers (D160); None for anyone else, and other topics.
    - A test user asking how to pay: there is nothing to pay.
    - Opened by an approval: it is open now, and its paid days, which also answers what is left to
      do. The code is only for someone who asks for it.
    - Past the extra days, the proof being checked: asked when the plan ends, it stays open."""
    if request is None:
        is_free = plan["is_test_user"] and topic is PlanTopic.HOW_TO_PAY
        return nothing_to_pay(chat.language) if is_free else None
    if is_open_by_approval(plan, request["state"]):
        is_told = topic is PlanTopic.PLAN_END or topic in FOLLOWS_THE_REQUEST - {PlanTopic.CODE}
        days = request["first_day"], request["active_until"]
        return opened_text(chat.language, *days) if is_told else None
    is_checked = plan["reason"] == "unpaid" and request["state"] == "proof_sent"
    return chat.lines.on_check if is_checked and topic is PlanTopic.PLAN_END else None


def nothing_to_pay(language: Language) -> str:
    """For a test user, who never pays (D160): what a renewal asked in general is answered."""
    renew = texts_for(language).topics[PlanTopic.RENEW.value]
    return renew.cases[renew.general].line(("test_user",), "whatsapp", ())


async def _menu(chat: PlanChat) -> PlanReply | None:
    if await chat.payments.plan(chat.user_id) is None:
        return None
    return PlanReply([], texts_for(chat.language).menu)


def _states(plan: PlanJson, mine: MyPlanRequestJson) -> tuple[PlanState, ...]:
    """The newest request's state while it is open, then why the person is on their plan: a
    line for either fits, the request's first. While a proof is checked the account isn't
    frozen, so the "unpaid" lines, which say it is, don't fit (D160)."""
    request = mine["request"]
    reasons: tuple[PlanState, ...] = (plan["reason"],)
    if do_paid_days_follow(plan):
        reasons = ("paid_next", "paid")
    elif plan["reason"] == "unpaid" and not is_frozen_for_not_paying(plan):
        reasons = ()
    # A test user never pays and has no deletion day, whatever they signed up for.
    if request is None or plan["is_test_user"]:
        return reasons
    match request["state"]:
        case "waiting_payment" | "proof_sent" | "rejected" | "approved":
            return (request["state"], *reasons)
        case _:  # active, cancelled or undone: no longer open, so the plan says it
            return reasons


def _open_request(mine: MyPlanRequestJson) -> PlanRequestJson | None:
    request = mine["request"]
    if request is None or request["state"] not in OPEN_STATES:
        return None
    return request


def _lines(
    question: PlanQuestion, facts: AnswerFacts, channel: Channel, states: tuple[PlanState, ...]
) -> list[str]:
    """Each case asked, or the general case and its pointer, filled with the values."""
    topic = facts.texts.topics[question.topic.value]
    values = placeholder_values(facts)
    asked = list(question.details) or [_general_case(question, topic)]
    subs = _sub_variants(question, facts, values)
    lines = [topic.cases[case].line(states, channel, subs) for case in asked]
    if not question.details and question.months is None and topic.more:
        lines.append(topic.more)
    # One message per question, so its pointer never arrives on its own.
    return ["\n".join(line.format_map(values) for line in lines)]


def _general_case(question: PlanQuestion, topic: TopicTexts) -> str:
    """The topic's general case, or its "not sold" case for a length that isn't sold."""
    is_unsold = question.months is not None and question.months not in SIGN_UP_MONTHS
    if is_unsold and NOT_SOLD in topic.cases:
        return NOT_SOLD
    return topic.general


def _sub_variants(
    question: PlanQuestion, facts: AnswerFacts, values: dict[str, str]
) -> tuple[str, ...]:
    """The named lines that fit, most specific first: a length said and sold, no contact
    set, the newest approval taken back, paying not open yet."""
    subs: list[str] = []
    if question.months is not None and question.months in SIGN_UP_MONTHS:
        subs.append(WITH_LENGTH)
    if "contact" not in values:
        subs.append(NO_CONTACT)
    newest = facts.mine["request"]
    if newest is not None and newest["state"] == "undone":
        subs.append(UNDONE)
    if not facts.mine["can_pay"]:
        subs.append(NOT_OPEN)
    return tuple(subs)
