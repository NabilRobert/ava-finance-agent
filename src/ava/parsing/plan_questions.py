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

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from ava.ask import plain_words
from ava.ask.plain_tokens import Token, normalized, tokens_of
from ava.parsing.amount import clean_text, find_amounts
from ava.parsing.plan_question_lexicon import (
    ASKING,
    CLEAR_NAMES,
    PLAN_LEXICON,
    PlanPhrase,
    PlanTopic,
    meaning_of,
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
# The topics whose questions may hold an amount ("salah transfer kelebihan 20rb gmn"). Such a
# message is asked, never an entry (drafts.py: _entry_unless_question asks this reader first).
# Not money back: "refund 50rb" is an entry.
TAKES_AN_AMOUNT: Final = frozenset({PlanTopic.PAYMENT_PROBLEM})
MONTHS_IN_A_YEAR: Final = 12
# R21 (D147): at most two answers to one message; more is the menu, not a wall of text.
MOST_ANSWERS: Final = 2


@dataclass(frozen=True)
class PlanQuestion:
    topic: PlanTopic
    months: int | None  # the length as said ("3 bulan" is 3, "setahun" 12); None: not said
    details: tuple[str, ...] = ()  # the cases asked ("discount"); empty: the topic in general


@dataclass(frozen=True)
class PlanMessage:
    """What a plan message asks, in the order asked: one or two questions, or none, which
    means it names the plan and asks nothing the reader knows, so the menu is the answer."""

    questions: tuple[PlanQuestion, ...]

    @property
    def is_menu(self) -> bool:
        return not self.questions


MENU: Final = PlanMessage(())
# Roles that only carry a question; a follow-up word is one too, inside a question (R22).
FILLER_ROLES: Final = frozenset({"filler", "plan_follow_up"})


@dataclass(frozen=True)
class FollowUp:
    months: int | None  # the length asked about; None: the last topic again ("terus gimana?")


def read_plan_message(text: str) -> PlanMessage | None:
    """What `text` asks about Yosan's plan; None when it isn't about the plan, a word of it
    is unknown, or a number in it is an amount rather than a length."""
    tokens = tokens_of(text, PLAN_LEXICON)
    if tokens is None:
        return _read_with_an_unknown_word(text)
    split = _without_lengths(tokens)
    if split is None:
        return _read_beside_an_amount(text)
    lengths, rest = split
    questions = _questions(rest)
    if questions is None or len(lengths) > 1:
        return None
    if not lengths:
        return questions
    if len(questions.questions) != 1 or questions.questions[0].topic not in TAKES_A_LENGTH:
        return None
    asked = questions.questions[0]
    return PlanMessage((PlanQuestion(asked.topic, lengths[0], asked.details),))


def _read_with_an_unknown_word(text: str) -> PlanMessage | None:
    """A payment question beside its amount, else the menu when the plan is named beyond
    doubt, else None: the message is not the plan's."""
    beside_an_amount = _read_beside_an_amount(text)
    if beside_an_amount is not None:
        return beside_an_amount
    return MENU if _names_the_plan_clearly(text) else None


def _read_beside_an_amount(text: str) -> PlanMessage | None:
    """The question once its amounts are taken out, when every topic it asks takes an
    amount; None otherwise ("kelebihan bayar parkir 5rb" stays an entry)."""
    cleaned = clean_text(text)
    amounts = find_amounts(cleaned)
    if not amounts:
        return None
    rest = cleaned
    for amount in reversed(amounts):
        rest = rest[: amount.start] + " " + rest[amount.end :]
    tokens = tokens_of(rest, PLAN_LEXICON)
    split = None if not tokens else _without_lengths(tokens)
    if split is None or split[0]:
        return None
    questions = _questions(split[1])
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


def _questions(tokens: list[Token]) -> PlanMessage | None:
    """The topics asked. A question beats an action ("cara bayar perpanjang paket" asks how
    to pay). An action needs a plan word beside it unless it stands alone among fillers
    ("perpanjang dong"), and a "no" turns it away ("gak mau upgrade"), never into the act.
    A phrase that is a plan question on its own vouches for the others: in "bayarnya bisa
    pake gopay ga", "bisa pake gopay" makes "bayarnya" the plan's."""
    phrases = [meaning_of(token) for token in tokens if token.role == "plan_topic"]
    has_plan_word = (
        any(token.role == "plan_word" for token in tokens)
        or any(phrase.names_the_plan for phrase in phrases)
        or any(_stands_on_its_own(phrase) for phrase in phrases)
    )
    stands_alone = sum(token.role not in FILLER_ROLES for token in tokens) == 1
    is_asking = any(_asks(token) for token in tokens)
    if any(_wants_a_plan_word(phrase, is_asking) for phrase in phrases) and not has_plan_word:
        return None
    if any(phrase.needs_company for phrase in phrases) and not (has_plan_word or stands_alone):
        return None
    asked = [phrase for phrase in phrases if not phrase.is_action]
    if phrases and not asked and any(token.role == "plan_no" for token in tokens):
        return MENU if has_plan_word else None
    if not phrases:
        return MENU if has_plan_word else None
    return _grouped(asked or phrases)


def _asks(token: Token) -> bool:
    return token.role == "plan_follow_up" and token.value == ASKING


def _wants_a_plan_word(phrase: PlanPhrase, is_asking: bool) -> bool:
    """Whether `phrase` still lacks the plan word it needs: "bayar kurang 5rb" is an entry,
    "bayar kurang 5rb gimana" asks about a payment (bug 202)."""
    return phrase.needs_plan_word or (phrase.needs_plan_word_or_asking and not is_asking)


def _stands_on_its_own(phrase: PlanPhrase) -> bool:
    """A question that needs no plan word. Actions never vouch: "gak mau upgrade" is turned
    away, not a plan message."""
    needs_one = phrase.needs_plan_word or phrase.needs_plan_word_or_asking
    return not (phrase.is_action or needs_one or phrase.needs_company)


def _grouped(phrases: list[PlanPhrase]) -> PlanMessage:
    """One question per topic, in the order asked, each with the cases named: two cases of
    one topic are both answered, three or more get the topic's general answer. More than
    MOST_ANSWERS lines in all is the menu (R21)."""
    topics = list(dict.fromkeys(phrase.topic for phrase in phrases))
    questions = tuple(PlanQuestion(topic, None, _details(phrases, topic)) for topic in topics)
    lines = sum(max(len(question.details), 1) for question in questions)
    return MENU if lines > MOST_ANSWERS else PlanMessage(questions)


def _details(phrases: list[PlanPhrase], topic: PlanTopic) -> tuple[str, ...]:
    named = tuple(dict.fromkeys(_details_of(phrases, topic)))
    return named if len(named) <= MOST_ANSWERS else ()


def _details_of(phrases: list[PlanPhrase], topic: PlanTopic) -> Iterator[str]:
    for phrase in phrases:
        if phrase.topic is topic and phrase.detail is not None:
            yield phrase.detail
