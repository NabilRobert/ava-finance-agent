"""Questions about Yosan's plans, read by code in every chat (D147): "brp harga paket",
"extend my plan 3 months", "プランを更新したい". No model reads them.

The reader is D125's (ask/plain_tokens.py: tokens_of) with a lexicon of its own
(parsing/plan_question_lexicon.py), so a question is understood only when EVERY word of it
is known: a topic phrase, a plan word, a length ("3 bulan", "setahun", "6ヶ月"), a "no", or
a word that only carries the question. Anything else ("perpanjang stnk", "langganan
netflix", a price such as "40rb") and it isn't a plan question, and the message goes on as
it does today. A message that names Yosan's plan beyond doubt but can't be read gets the
menu instead of the model.

The words are data, in parsing/plan_question_words/ (its docstring says how to add one).
"""

from dataclasses import dataclass
from typing import Final

from ava.ask import plain_words
from ava.ask.plain_tokens import Token, normalized, tokens_of
from ava.parsing.amount import clean_text, find_amounts
from ava.parsing.plan_question_amounts import TAKES_AN_AMOUNT, says_not_yet
from ava.parsing.plan_question_everyday import is_everyday_money
from ava.parsing.plan_question_grouping import MENU, PlanMessage, PlanQuestion, grouped
from ava.parsing.plan_question_lexicon import (
    ASKING,
    CLEAR_NAMES,
    PLAN_LEXICON,
    PlanTopic,
    meaning_of,
)
from ava.parsing.plan_question_money import is_money_talk
from ava.parsing.plan_question_names import names_another_thing
from ava.parsing.plan_question_parts import asks_by_its_part, paired_phrases
from ava.parsing.plan_question_vouching import (
    has_a_topic_said_twice,
    stands_on_its_own,
    wants_a_plan_word,
)

__all__ = [
    "TAKES_A_LENGTH",
    "FollowUp",
    "PlanMessage",
    "PlanQuestion",
    "PlanTopic",
    "read_follow_up",
    "read_plan_length",
    "read_plan_message",
    "read_plan_question",
]

# A length only makes sense for these: "perpanjang 3 bulan", "harga 6 bulan".
TAKES_A_LENGTH: Final = frozenset({PlanTopic.RENEW, PlanTopic.SIGN_UP, PlanTopic.PRICE})
MONTHS_IN_A_YEAR: Final = 12
QUESTION_MARKS: Final = ("?", "？")
# Roles that only carry a question; a follow-up word is one too, inside a question (R22),
# and so are the words that ask: "bisa", "ada", and "berapa", which also asks a length's
# price ("brp 3 bln").
ASKING_ROLES: Final = frozenset({"plan_asking", "how_much"})
# A part alone is a small word: "pulsa admin 2rb" (plan_question_parts.py).
FILLER_ROLES: Final = frozenset({"filler", "plan_follow_up", "plan_part"}) | ASKING_ROLES


@dataclass(frozen=True)
class FollowUp:
    months: int | None  # the length asked about; None: the last topic again ("terus gimana?")


def read_plan_message(text: str, is_after_a_plan_answer: bool = False) -> PlanMessage | None:
    """What `text` asks about Yosan's plan; None when it isn't about the plan, a word of it
    is unknown, or a number in it is an amount rather than a length. A money word needs a
    word that can only mean the plan, unless it asks no amount right after a plan answer
    (bug 207); and another thing's package or account ("paket lebaran") is not the plan's."""
    if names_another_thing(text):
        return None
    tokens = tokens_of(text, PLAN_LEXICON)
    if is_money_talk(text, tokens, is_after_a_plan_answer):
        # A clear name always holds a plan word, so it only matters beside an unknown word.
        return MENU if _names_the_plan_clearly(text) else None
    if tokens is not None and is_everyday_money(text, tokens):
        return None
    return _read_tokens(text, tokens)


def _read_tokens(text: str, tokens: list[Token] | None) -> PlanMessage | None:
    """`text` read from its tokens; None (`tokens`) means a word of it is unknown."""
    if tokens is None:
        return _read_with_an_unknown_word(text)
    split = _without_lengths(tokens)
    if split is None:
        return _read_beside_an_amount(text)
    lengths, rest = split
    is_asked = text.rstrip().endswith(QUESTION_MARKS)
    questions = _questions(rest, is_asked) if rest or not lengths else None
    if _asks_the_price(questions, rest, has_a_length=bool(lengths)):
        questions = PlanMessage((PlanQuestion(PlanTopic.PRICE, None),))
    if questions is None or len(lengths) > 1:
        return None
    if not lengths:
        return questions
    if len(questions.questions) != 1 or questions.questions[0].topic not in TAKES_A_LENGTH:
        return None
    asked = questions.questions[0]
    return PlanMessage((PlanQuestion(asked.topic, lengths[0], asked.details),))


def _asks_the_price(questions: PlanMessage | None, rest: list[Token], has_a_length: bool) -> bool:
    """Whether a word that asks how much, with no topic beside it, asks the price: beside
    the plan's name ("paket pribadi brp", "pribadi 6 bulan berapa") or a length ("brp 3
    bln"). Without one, a length asks nothing ("3 bulan", "langganan 3 bulan")."""
    if not any(token.role == "how_much" for token in rest):
        return False
    if any(token.role == "plan_topic" for token in rest):
        return False  # a topic was said: its own answer, or the menu for too many (R21)
    if questions is not None:
        return questions.is_menu
    return has_a_length and all(token.role in FILLER_ROLES for token in rest)


def _read_with_an_unknown_word(text: str) -> PlanMessage | None:
    """A payment question beside its amount, else the menu when the plan is named beyond
    doubt, else None: the message is not the plan's."""
    beside_an_amount = _read_beside_an_amount(text)
    if beside_an_amount is not None:
        return beside_an_amount
    return MENU if _names_the_plan_clearly(text) else None


def _read_beside_an_amount(text: str) -> PlanMessage | None:
    """The question once its amounts are taken out, when every topic it asks takes an
    amount and a word or a question mark asks ("tf kelebihan 20rb gimana"); None otherwise,
    since an entry always holds an amount ("dibayarin 30rb", "kelebihan bayar parkir 5rb")."""
    cleaned = clean_text(text)
    amounts = find_amounts(cleaned)
    if not amounts:
        return None
    rest = cleaned
    for amount in reversed(amounts):
        rest = rest[: amount.start] + " " + rest[amount.end :]
    tokens = tokens_of(rest, PLAN_LEXICON)
    is_read = bool(tokens) and not is_everyday_money(text, tokens or [])
    split = _without_lengths(tokens or []) if is_read else None
    if split is None or split[0]:
        return None
    is_asked = text.rstrip().endswith(QUESTION_MARKS)
    after = cleaned[amounts[-1].end :]
    if not (is_asked or _is_asking(split[1]) or says_not_yet(after, split[1])):
        return None
    questions = _questions(split[1], is_asked)
    if questions is None or questions.is_menu:
        return None
    if any(question.topic not in TAKES_AN_AMOUNT for question in questions.questions):
        return None
    return questions


def read_plan_question(text: str) -> PlanQuestion | None:
    """The one plan question `text` asks; None for anything else, the menu and two
    questions included."""
    message = read_plan_message(text)
    if message is None or len(message.questions) != 1:
        return None
    return message.questions[0]


def read_plan_length(text: str) -> int | None:
    """The months of a message that is only a length ("3 bulan", "setahun"), the answer to
    "how long?" (D148); None for anything else, a number alone included."""
    split = _without_lengths(tokens_of(text, PLAN_LEXICON) or [])
    if split is None:
        return None
    lengths, rest = split
    return lengths[0] if len(lengths) == 1 and not rest else None


def read_follow_up(text: str) -> FollowUp | None:
    """A message that only follows up the last plan answer (R22): follow-up words and
    fillers, with at most one length ("kalau 6 bulan?", "terus gimana?", "yang 1 tahun?").
    None for anything else; a number with no unit is still an amount."""
    tokens = tokens_of(text, PLAN_LEXICON)
    split = None if tokens is None else _without_lengths(tokens)
    if split is None:
        return None
    lengths, rest = split
    if len(lengths) > 1 or any(token.role not in FILLER_ROLES for token in rest):
        return None
    if lengths:
        return FollowUp(lengths[0])
    if any(token.role == "plan_follow_up" for token in rest):
        return FollowUp(None)
    return None


def _names_the_plan_clearly(text: str) -> bool:
    """A clear name ("paket pribadi") among words the reader doesn't know. Japanese names
    are looked for inside the text, as it has no spaces."""
    plain = " ".join(normalized(text).split())
    padded = f" {plain} "
    for name in CLEAR_NAMES:
        if f" {name} " in padded:
            return True
        if not name.isascii() and name in plain:
            return True
    return False


def _without_lengths(tokens: list[Token]) -> tuple[list[int], list[Token]] | None:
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


def _questions(tokens: list[Token], is_asked: bool) -> PlanMessage | None:
    """The topics asked. A question beats an action ("cara bayar perpanjang paket" asks how
    to pay). An action needs a plan word beside it unless it stands alone among fillers
    ("perpanjang dong"), and a "no" turns it away ("gak mau upgrade"), never into the act.
    A phrase that is a plan question on its own vouches for the others: in "bayarnya bisa
    pake gopay ga", "bisa pake gopay" makes "bayarnya" the plan's. A word marked "?" waits
    for a word that asks ("bisa nyicil"), or a question mark (`is_asked`), since alone it
    may be an entry's ("nyicil")."""
    is_asking = is_asked or _is_asking(tokens)
    phrases = [meaning_of(token) for token in tokens if token.role == "plan_topic"]
    phrases += paired_phrases(tokens)
    names_the_plan = any(token.role == "plan_word" for token in tokens) or any(
        phrase.names_the_plan for phrase in phrases
    )
    has_plan_word = (
        names_the_plan
        or any(token.role == "plan_thing" for token in tokens)
        or any(stands_on_its_own(phrase, is_asking=False) for phrase in phrases)
        or has_a_topic_said_twice(phrases)
    )
    # A "?" word asked vouches for the actions beside it and its own topic's words ("ada
    # promo natal?"), not another topic's: "istri bisa beli apa" is a purchase (bug 207).
    asked_topics = {
        phrase.topic for phrase in phrases if phrase.needs_plan_word_or_asking and is_asking
    }
    stands_alone = sum(token.role not in FILLER_ROLES for token in tokens) == 1
    if not has_plan_word and any(
        wants_a_plan_word(phrase, is_asking) and phrase.topic not in asked_topics
        for phrase in phrases
    ):
        return None
    if any(phrase.needs_company for phrase in phrases) and not (
        has_plan_word or asked_topics or stands_alone
    ):
        return None
    asked = [phrase for phrase in phrases if not phrase.is_action]
    # "gak mau daftar" turns an action away; a case of one is asked ("wajib isi nomor ga").
    names_a_case = any(phrase.detail is not None for phrase in phrases)
    if phrases and not (asked or names_a_case) and any(token.role == "plan_no" for token in tokens):
        return MENU if names_the_plan else None
    if not phrases:
        return MENU if names_the_plan else None
    return grouped(asked or phrases)


def _is_asking(tokens: list[Token]) -> bool:
    """A word that asks ("gimana", "bisa", "ada", "berapa"), or a "no" that ends the
    message, Indonesian's question tag: "kode promo ada ga", "refund gak"."""
    if any(
        _asks(token) or token.role in ASKING_ROLES or asks_by_its_part(token) for token in tokens
    ):
        return True
    # A part is a small word: "ada promo ga min" still ends on its "ga".
    said = [token for token in tokens if token.role != "plan_part"]
    return bool(said) and said[-1].role == "plan_no"


def _asks(token: Token) -> bool:
    return token.role == "plan_follow_up" and token.value == ASKING
