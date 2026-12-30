""" "sudah bayar" on WhatsApp (D160): where the person's payment stands, read by code.

Yosan can't write first on WhatsApp, so someone who paid asks. The answer is only read from
Ava: saying it never approves, activates or postpones anything. It works while the account
is frozen for not paying, and never reaches a model.
"""

import re
from typing import Final

from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic
from ava.parsing.typed_words import normal_word
from bot import plan_chat
from bot.plan_answers import AnswerRules, answer_plan_message
from bot.plan_chat import PlanChat
from bot.plan_standing import is_opened

# What makes payment words a payment already made. "bayar" or "pembayaran" without one of
# these is a question about paying, answered as before.
DONE_WORDS: Final = frozenset(
    {
        "sudah", "udah", "dah", "sdh", "udh", "telah", "lunas", "dibayar", "terbayar",
        "ditransfer", "already", "have", "ve", "done", "paid", "transferred",
    }
)  # fmt: skip
# The check's own answer, which has a line for each plan state (bot/plan_answer_texts).
WHERE_IT_STANDS: Final = PlanMessage((PlanQuestion(PlanTopic.PAYMENT_CHECK, None, ("how_long",)),))


def says_it_is_paid(text: str) -> bool:
    """Only payment words, one of them saying it is done. With an amount or a thing beside
    them ("sudah bayar listrik 200rb") it is an entry."""
    words = set(re.findall(r"\w+", normal_word(text)))
    return read_payment_text(text) == "only" and bool(words & DONE_WORDS)


async def where_the_payment_stands(chat: PlanChat, rules: AnswerRules) -> list[str] | None:
    """No proof yet, being checked, rejected with the reason, approved, or open again by an
    approval; with no request open, until which day the plan is active or that there is no
    payment. None while plans are off."""
    request = await plan_chat.open_request(chat)
    if request is None:
        reply = await answer_plan_message(chat, WHERE_IT_STANDS, rules)
        return None if reply is None else reply.lines
    if request["state"] == "waiting_payment":
        return [chat.lines.send_photo]
    is_approved = request["state"] == "approved"
    if is_approved and await is_opened(chat.payments, chat.user_id):  # no code to ask for
        days = request["first_day"], request["active_until"]
        return [plan_chat.opened_text(chat.language, *days)]
    return rules.step(chat, request)
