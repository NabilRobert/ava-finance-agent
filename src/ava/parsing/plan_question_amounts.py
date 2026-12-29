"""A plan question that holds an amount (bug 202): which topics may hold one, and when a
payment check with its amount asks. Read by plan_questions.py's amount path, which the
draft endpoint asks before it makes an entry (drafts.py: _entry_unless_question).
"""

import re
from typing import Final

from ava.ask.plain_tokens import Token, tokens_of
from ava.parsing.plan_question_lexicon import PLAN_LEXICON, PlanTopic, meaning_of

# The topics whose questions may hold an amount ("salah transfer kelebihan 20rb gmn"). Such a
# message is asked, never an entry (drafts.py: _entry_unless_question asks this reader first).
# A payment check too: "transfer 40rb udah diterima?" asks whether that payment arrived.
# Not money back: "refund 50rb" is an entry.
TAKES_AN_AMOUNT: Final = frozenset({PlanTopic.PAYMENT_PROBLEM, PlanTopic.PAYMENT_CHECK})
WORD: Final = re.compile(r"[^\W\d]+")


def says_not_yet(after_the_amount: str, tokens: list[Token]) -> bool:
    """Whether a payment check says "not yet" after its amount, which asks how that payment
    stands: "transfer 40rb kok belum aktif", "i paid 40k, not active". Without it the words
    tell of a payment, as an entry does ("udah bayar 50rb", "transfer 40rb udah masuk")."""
    if not any(
        meaning_of(token).topic == PlanTopic.PAYMENT_CHECK
        for token in tokens
        if token.role == "plan_topic"
    ):
        return False
    return any(
        tokens_of(word, PLAN_LEXICON) == [Token("plan_no")]
        for word in WORD.findall(after_the_amount)
    )
