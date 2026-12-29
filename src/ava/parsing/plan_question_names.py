"""Another thing's package, subscription or account (D147). "paket lebaran" is a holiday
package, "langganan gopay" a GoPay subscription and "my gopay account" a GoPay account:
a name (names.txt) right beside a plan word or one of Yosan's things says whose it is, so
the message is not about Yosan's plan. An unknown word there ("paket data", "langganan
netflix") already keeps the message out, as every word must be known.
"""

import re
from typing import Final

from ava.ask.plain_tokens import tokens_of
from ava.parsing.plan_question_lexicon import PLAN_LEXICON
from ava.parsing.plan_question_money import phrases_of

WORD: Final = re.compile(r"[\w'-]+")
NAMES: Final = phrases_of("names")
PLAN_ROLES: Final = frozenset({"plan_word", "plan_thing"})


def names_another_thing(text: str) -> bool:
    """Whether a name sits right before or after a plan word in `text`."""
    words = WORD.findall(text.lower())
    for at, word in enumerate(words):
        if _is_a_plan_word(word) and _has_a_name_beside(words, at):
            return True
    return False


def _is_a_plan_word(word: str) -> bool:
    tokens = tokens_of(word, PLAN_LEXICON)
    return tokens is not None and len(tokens) == 1 and tokens[0].role in PLAN_ROLES


def _has_a_name_beside(words: list[str], at: int) -> bool:
    for name in NAMES:
        size = len(name)
        if (
            tuple(words[at + 1 : at + 1 + size]) == name
            or tuple(words[max(at - size, 0) : at]) == name
        ):
            return True
    return False
