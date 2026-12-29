"""The message right after a plan answer (D147): a pick from the menu, a follow-up (R22) or
thanks (case 58), read against what bot/plan_memory.py kept. Any other message is None and
goes on as it would have.

- After the menu, its number or its label picks a topic ("2", "cara bayar"). At any other
  time a number is an amount, so it is never read as a pick then.
- After an answer, follow-up words with a length ask again with that length: the same
  topic when it takes one (price, sign-up, renew), else the price. Without a length they
  ask the same topic again, in today's state.
- Thanks or "ok" gets the chat's one thanks line, with no model.
- A money word may mean the plan here ("kalo udah abis?"), as at no other time (bug 207).
"""

from dataclasses import dataclass

from ava.ask.plain_tokens import normalized
from ava.ask.router import is_thanks
from ava.parsing.plan_questions import (
    TAKES_A_LENGTH,
    PlanMessage,
    PlanQuestion,
    PlanTopic,
    read_follow_up,
    read_plan_message,
)
from ava.parsing.plan_words import PLAN_WORDS
from ava_client.payments import MENU_COUNTED_AS, CountedOutcomeName, PlanPayments
from bot.plan_answers import AnswerRules, PlanReply, answer_plan_question, texts_for
from bot.plan_chat import PlanChat
from bot.plan_memory import LastPlanAnswer, PlanMemory
from bot.plan_texts import MenuTexts

# Around a picked number or label: "2.", "cara bayar?"
AROUND_A_PICK = " .,!?。、！？"


@dataclass(frozen=True)
class AfterPlan:
    question: PlanQuestion | None  # None: thanks, answered with the chat's thanks line
    is_picked: bool  # chosen from the menu, so it is counted as picked


def read_after_plan(last: LastPlanAnswer, text: str, menu: MenuTexts) -> AfterPlan | None:
    """What `text` asks after the last plan answer; None when it is anything else."""
    if is_thanks(text):
        return AfterPlan(None, is_picked=False)
    if last.topic is None:
        topic = picked_topic(text, menu)
        return None if topic is None else AfterPlan(PlanQuestion(topic, None), is_picked=True)
    follow_up = read_follow_up(text)
    if follow_up is None:
        return _money_word_after_plan(text)
    if follow_up.months is None:
        return AfterPlan(PlanQuestion(last.topic, None), is_picked=False)
    topic = last.topic if last.topic in TAKES_A_LENGTH else PlanTopic.PRICE
    return AfterPlan(PlanQuestion(topic, follow_up.months), is_picked=False)


def _money_word_after_plan(text: str) -> AfterPlan | None:
    """Right after a plan answer, a money word may mean the plan ("kalo udah abis?"), which
    at any other time is about spending (bug 207). Only one question read that way, and only
    when the plain reading turned it away; anything else goes on as it would have."""
    if read_plan_message(text) is not None:
        return None
    message = read_plan_message(text, is_after_a_plan_answer=True)
    if message is None or len(message.questions) != 1:
        return None
    return AfterPlan(message.questions[0], is_picked=False)


def picked_topic(text: str, menu: MenuTexts) -> PlanTopic | None:
    """The topic of the menu item whose number or label `text` is; None for anything else."""
    said = normalized(text).strip(AROUND_A_PICK)
    for number, item in enumerate(menu.items, start=1):
        if said in (str(number), normalized(item.label)):
            return PlanTopic(item.topic)
    return None


@dataclass(frozen=True)
class PlanCount:
    """One more for how a plan message was answered: no person, no text (D147)."""

    topic: str  # a topic's value, or "menu"
    outcome: CountedOutcomeName


@dataclass(frozen=True)
class CountedReply:
    reply: PlanReply
    counts: list[PlanCount]  # sent once the reply is out, so a slow Ava never delays it


async def answer_after_plan(
    chat: PlanChat, after: AfterPlan, rules: AnswerRules, memory: PlanMemory, now: float
) -> CountedReply | None:
    """The reply to a pick, a follow-up or thanks, which is not counted; None while plans
    are off."""
    if after.question is None:
        thanks = texts_for(chat.language).chat.thanks
        return CountedReply(PlanReply([thanks.format(plan_word=PLAN_WORDS[chat.language][0])]), [])
    lines = await answer_plan_question(chat, after.question, rules)
    if lines is None:
        return None
    asked = PlanMessage((after.question,))
    remember_plan_reply(memory, chat.user_id, asked, now)
    outcome: CountedOutcomeName = "picked" if after.is_picked else "answered"
    return CountedReply(PlanReply(lines), counts_of(asked, outcome))


def remember_plan_reply(memory: PlanMemory, user_id: str, asked: PlanMessage, now: float) -> None:
    """Keeps the topic answered last, or that the menu was shown, for the next message."""
    memory.keep(user_id, None if asked.is_menu else asked.questions[-1].topic, now)


def counts_of(asked: PlanMessage, outcome: CountedOutcomeName) -> list[PlanCount]:
    """Each topic answered, or the menu shown."""
    if asked.is_menu:
        return [PlanCount(MENU_COUNTED_AS, "answered")]
    return [PlanCount(question.topic.value, outcome) for question in asked.questions]


async def send_counts(payments: PlanPayments, counts: list[PlanCount]) -> None:
    """After the reply: a count is never worth delaying or failing one over."""
    for count in counts:
        await payments.count_answer(count.topic, count.outcome)
