"""The lengths in a plan question (D147): "3 bulan", "setahun", and two of them compared
("lebih hemat mana 3 bulan atau 12 bulan"). parsing/plan_questions.py reads the rest.
"""

from typing import Final

from ava.ask import plain_words
from ava.ask.plain_tokens import Lexicon, Token, tokens_of
from ava.parsing.plan_question_lexicon import LANGUAGES, PLAN_LEXICON, word_lines

MONTHS_IN_A_YEAR: Final = 12
# Roles that only carry a question; a follow-up word is one too, inside a question (R22),
# and so are the words that ask: "bisa", "ada", and "berapa", which also asks a length's
# price ("brp 3 bln").
ASKING_ROLES: Final = frozenset({"plan_asking", "how_much"})
# A part alone is a small word: "pulsa admin 2rb" (plan_question_parts.py).
FILLER_ROLES: Final = frozenset({"filler", "plan_follow_up", "plan_part"}) | ASKING_ROLES
# The words of choosing.txt: read only beside two lengths, so they sit in a lexicon of their own.
CHOOSING: Final = "plan_choosing"
COMPARING_LEXICON: Final[Lexicon] = PLAN_LEXICON | {
    word: Token(CHOOSING) for language in LANGUAGES for word in word_lines(language, "choosing")
}
BESIDE_TWO_LENGTHS: Final = FILLER_ROLES | {CHOOSING, "plan_word", "plan_no"}


def compares_lengths(text: str) -> bool:
    """Whether `text` asks which of two lengths is better or cheaper. The two lengths make it
    the plan's without its name; one word that is something else's ("cicilan 3 bulan atau 12
    bulan") and it isn't."""
    split = without_lengths(tokens_of(text, COMPARING_LEXICON) or [])
    if split is None:
        return False
    lengths, rest = split
    roles = {token.role for token in rest}
    return len(set(lengths)) > 1 and CHOOSING in roles and roles <= BESIDE_TWO_LENGTHS


def without_lengths(tokens: list[Token]) -> tuple[list[int], list[Token]] | None:
    """The lengths said, in months, and the other tokens. None when a number is not a
    length: "langganan 40000" is a price, so the message is an entry."""
    lengths: list[int] = []
    rest: list[Token] = []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        after = tokens[position + 1] if position + 1 < len(tokens) else None
        if token.role == "count" and after is not None and after.role == "plan_unit":
            lengths.append(int(token.value) * int(after.value))
            position += 2
            continue
        length = _length_alone(token)
        if length is not None:
            lengths.append(length)
        elif token.role in ("count", "plan_unit", "month", "year"):
            return None
        else:
            rest.append(token)
        position += 1
    return lengths, rest


def _length_alone(token: Token) -> int | None:
    """ "setahun", or Japanese "1年", which the tokens read as a year too small to be one."""
    if token.role == "plan_length":
        return int(token.value)
    if token.role == "year" and int(token.value) < plain_words.EARLIEST_YEAR:
        return int(token.value) * MONTHS_IN_A_YEAR
    return None
