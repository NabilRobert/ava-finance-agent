"""Questions about Yosan's plans, read by code in every chat (D147): "brp harga paket",
"extend my plan 3 months", "プランを更新したい". No model reads them.

The reader is D125's (ask/plain_tokens.py: tokens_of) with a lexicon of its own, so a
question is understood only when EVERY word of it is known: a topic phrase, a plan word, a
length ("3 bulan", "setahun", "6ヶ月"), or a word that only carries the question. Anything
else ("perpanjang stnk", "langganan netflix", a price such as "40rb") and it isn't a plan
question, and the message goes on as it does today.

The words are data, in parsing/plan_question_words/ (its docstring says how to add one).
"""

from dataclasses import dataclass
from enum import StrEnum
from importlib.resources import files
from typing import Final

from ava.ask import plain_words
from ava.ask.plain_tokens import Lexicon, Token, normalized, tokens_of


class PlanTopic(StrEnum):
    """What a plan question is about; each has one answer in the chats."""

    RENEW = "renew"  # extend a paid plan or a free month
    SIGN_UP = "sign_up"  # from Gratis to Pribadi
    PRICE = "price"
    STATUS = "status"  # which plan, until when
    HOW_TO_PAY = "how_to_pay"
    PAYMENT_CHECK = "payment_check"  # was the payment or its proof seen
    CODE = "code"  # the plan code a payment carries
    MONEY_BACK = "money_back"
    STOP = "stop"


@dataclass(frozen=True)
class PlanQuestion:
    topic: PlanTopic
    months: int | None  # the length as said ("3 bulan" is 3, "setahun" 12); None: not said


LANGUAGES: Final = ("id", "en", "ja")
WORDS: Final = files("ava.parsing.plan_question_words")
ACTION_MARK: Final = "!"  # an action word: only beside a plan word, or as the whole message
NOTE_MARK: Final = "#"
# The topics that are things to do. When a message names one and also asks something
# ("cara bayar perpanjang"), the question is what it asks.
ACTIONS: Final = frozenset({PlanTopic.RENEW, PlanTopic.SIGN_UP, PlanTopic.STOP})
# A length only makes sense for these: "perpanjang 3 bulan", "harga 6 bulan".
TAKES_A_LENGTH: Final = frozenset({PlanTopic.RENEW, PlanTopic.SIGN_UP, PlanTopic.PRICE})
MONTHS_IN_A_YEAR: Final = 12
MONTHS_MARK: Final = "="  # "setahun = 12" in units.txt and lengths.txt


def word_lines(language: str, name: str) -> list[str]:
    path = WORDS.joinpath(language, f"{name}.txt")
    read = (" ".join(normalized(line).split()) for line in path.read_text().splitlines())
    return [line for line in read if line and not line.startswith(NOTE_MARK)]


def months_words(lines: list[str], where: str) -> list[tuple[str, int]]:
    """ "setahun = 12": each word and the months it means. `where` names the file."""
    found: list[tuple[str, int]] = []
    for line in lines:
        word, mark, months = line.rpartition(MONTHS_MARK)
        if not mark or not months.strip().isdecimal():
            raise ValueError(f"{where}: {line!r} must read 'word = months'")
        found.append((word.strip(), int(months)))
    return found


def add_word(lexicon: Lexicon, phrase: str, token: Token) -> None:
    """One phrase, one meaning: a phrase in two topics is a mistake in the word files."""
    known = lexicon.get(phrase)
    if known is not None and known != token:
        raise ValueError(f"plan word {phrase!r} means both {known} and {token}: keep one")
    lexicon[phrase] = token


def _topic_words(lexicon: Lexicon, language: str) -> None:
    for topic in PlanTopic:
        for line in word_lines(language, topic.value):
            if line.startswith(ACTION_MARK):
                add_word(
                    lexicon, line.removeprefix(ACTION_MARK).strip(), Token("plan_action", topic)
                )
            else:
                add_word(lexicon, line, Token("plan_topic", topic))


def _build_lexicon() -> Lexicon:
    lexicon: Lexicon = {}
    for name, number in plain_words.COUNT_WORDS.items():
        add_word(lexicon, name, Token("count", number))
    for language in LANGUAGES:
        for unit, months in months_words(word_lines(language, "units"), f"{language}/units.txt"):
            add_word(lexicon, unit, Token("plan_unit", months))
        for phrase, months in months_words(
            word_lines(language, "lengths"), f"{language}/lengths.txt"
        ):
            add_word(lexicon, phrase, Token("plan_length", months))
        for line in word_lines(language, "plan"):
            add_word(lexicon, line, Token("plan_word"))
        for line in word_lines(language, "fillers"):
            add_word(lexicon, line, Token("filler"))
        _topic_words(lexicon, language)
    return lexicon


PLAN_LEXICON: Final = _build_lexicon()


def read_plan_question(text: str) -> PlanQuestion | None:
    """The plan question `text` asks; None when it isn't one, or a word of it is unknown."""
    tokens = tokens_of(text, PLAN_LEXICON)
    if not tokens:
        return None
    split = _without_lengths(tokens)
    if split is None:
        return None
    lengths, rest = split
    topic = _topic(rest, is_whole_message=len(rest) == 1)
    if topic is None or len(lengths) > 1:
        return None
    if lengths and topic not in TAKES_A_LENGTH:
        return None
    return PlanQuestion(topic, lengths[0] if lengths else None)


def read_plan_length(text: str) -> int | None:
    """The months of a message that is only a length ("3 bulan", "setahun"), the answer to
    "how long?" (D148); None for anything else, a number alone included."""
    split = _without_lengths(tokens_of(text, PLAN_LEXICON) or [])
    if split is None:
        return None
    lengths, rest = split
    return lengths[0] if len(lengths) == 1 and not rest else None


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


def _topic(tokens: list[Token], *, is_whole_message: bool) -> PlanTopic | None:
    """The one topic named. A question beats an action ("cara bayar perpanjang paket" asks
    how to pay); two questions, or two actions, are no answer rather than a guess. An action
    word needs a plan word beside it unless it is the whole message, but for a length
    ("perpanjang 3 bulan")."""
    named = {
        PlanTopic(token.value) for token in tokens if token.role in ("plan_topic", "plan_action")
    }
    asked = named - ACTIONS
    if len(asked) > 1 or (not asked and len(named) != 1):
        return None
    has_plan_word = any(token.role == "plan_word" for token in tokens)
    has_action_word = any(token.role == "plan_action" for token in tokens)
    if has_action_word and not has_plan_word and not is_whole_message:
        return None
    return next(iter(asked or named))
