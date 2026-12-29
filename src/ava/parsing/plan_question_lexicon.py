"""The plan reader's words (D147), loaded from parsing/plan_question_words/ into one lexicon
for D125's tokens_of. parsing/plan_questions.py reads messages with it; this file only says
what each phrase means.

A topic phrase's token holds an index into PLAN_PHRASES, where its meaning lives: the topic,
the case it names (a "detail", such as price/discount), whether it is an action, whether it
counts only beside a plan word, and whether it names the plan itself ("harga paket").
"""

from dataclasses import dataclass
from enum import StrEnum
from importlib.resources import files
from typing import Final, Literal

from ava.ask import plain_words
from ava.ask.plain_tokens import Lexicon, Role, Token, normalized


class PlanTopic(StrEnum):
    """What a plan question is about; each has its answers in the chats (the cases each
    covers are in docs/guide/plan-questions.md)."""

    ABOUT = "about"  # what Pribadi is, how it differs from Gratis
    FREE_STUFF = "free_stuff"  # what stays free on Gratis
    PRICE = "price"
    PROMO = "promo"  # promo codes, rewards for inviting
    FREE_MONTH = "free_month"
    SIGN_UP = "sign_up"  # from Gratis to Pribadi
    RENEW = "renew"  # extend a paid plan or a free month
    STATUS = "status"  # which plan, until when
    LIMITS = "limits"  # the question and receipt limits
    PLAN_END = "plan_end"  # what happens when a plan ends
    START_DAY = "start_day"  # when a plan starts
    HOW_TO_PAY = "how_to_pay"
    SAFETY = "safety"  # scams, who runs Yosan
    PROOF = "proof"  # the transfer proof
    PAYMENT_CHECK = "payment_check"  # was the payment or its proof seen
    REJECTED = "rejected"
    PAYMENT_PROBLEM = "payment_problem"  # a wrong or a split payment
    MONEY_BACK = "money_back"
    CODE = "code"  # the plan code a payment carries
    STOP = "stop"
    SHARING = "sharing"  # paying for or sharing with someone else
    RECEIPT = "receipt"  # an invoice for a payment
    BUSINESS = "business"
    ONE_ACCOUNT = "one_account"  # the web and the chats are one account
    WEB_ACCESS = "web_access"  # reaching the Paket page
    DELETE_ACCOUNT = "delete_account"
    PAUSED = "paused"  # an account paused by the admin
    REMINDERS = "reminders"
    DOWNTIME = "downtime"
    TALK_TO_US = "talk_to_us"


@dataclass(frozen=True)
class PlanPhrase:
    """What one phrase of the word files means."""

    topic: PlanTopic
    detail: str | None  # the case it names ("discount"); None: the topic in general
    needs_company: bool  # "perpanjang", "bayar": beside a plan word, or the whole message
    needs_plan_word: bool  # "daftar", "diskon": only beside a plan word, even alone
    # "transfer kurang": beside a plan word, or beside a word that asks ("gimana", bug 202)
    needs_plan_word_or_asking: bool
    names_the_plan: bool  # "harga paket": holds a plan word itself

    @property
    def is_action(self) -> bool:
        return self.topic in ACTIONS


# The topics that are things to do. When a message names one and also asks something
# ("cara bayar perpanjang"), the question is what it asks.
ACTIONS: Final = frozenset({PlanTopic.RENEW, PlanTopic.SIGN_UP, PlanTopic.STOP})
LANGUAGES: Final = ("id", "en", "ja")
# The value of a thing that is a person's money ("uangku"), which never names the plan beside
# a money word (plan_question_money.py).
MONEY_THING: Final = "money"
# The parts of parts.txt, which plan_question_parts.py pairs into cases.
type Part = Literal["who", "doubt", "number", "why", "shared"]
PARTS: Final[tuple[Part, ...]] = ("who", "doubt", "number", "why", "shared")
WORDS: Final = files("ava.parsing.plan_question_words")
NOTE_MARK: Final = "#"
ACTION_MARK: Final = "!"  # an action: only beside a plan word, or as the whole message
PLAN_ONLY_MARK: Final = "+"  # only beside a plan word, even as the whole message
# In a topic file: "+", or beside a word that asks. In follow_ups.txt: a word that asks ("gimana", "what now"), so "transfer kurang 10rb gimana" is a question, not an entry.
ASKING_MARK: Final = "?"
ASKING: Final = "asks"  # the value of a follow-up token marked "?"
TOPIC_MARKS: Final = ACTION_MARK + PLAN_ONLY_MARK + ASKING_MARK
CLEAR_NAME_MARK: Final = "*"  # in plan.txt: names Yosan's plan beyond doubt ("paket pribadi")
MONTHS_MARK: Final = "="  # "setahun = 12" in units.txt, lengths.txt and counts.txt
# In fillers.txt: a word that asks how much ("berapa"), so "brp 3 bln" asks a length's price,
# and one that asks ("bisa", "ada"), which a "?" phrase waits for. Both are kept as tokens
# ("how_much", "plan_asking"), which the reader counts as fillers.
HOW_MUCH_MARK: Final = "$"
FILLER_ROLE_BY_MARK: Final[dict[str, Role]] = {
    HOW_MUCH_MARK: "how_much",
    ASKING_MARK: "plan_asking",
}
# The files of numbers, and the role each word in them gets: "bulan = 1" is a unit after a
# number ("3 bulan"), "setahun = 12" a length said alone, "三 = 3" a number written out.
NUMBER_FILES: Final[dict[str, Role]] = {
    "units": "plan_unit", "lengths": "plan_length", "counts": "count",
}  # fmt: skip
DETAIL_START: Final = "["  # "[discount]" starts a case's phrases in a topic file
DETAIL_END: Final = "]"


def word_lines(language: str, name: str) -> list[str]:
    path = WORDS.joinpath(language, f"{name}.txt")
    read = (" ".join(normalized(line).split()) for line in path.read_text().splitlines())
    return [line for line in read if line and not line.startswith(NOTE_MARK)]


def months_words(lines: list[str], where: str) -> list[tuple[str, int]]:
    """ "setahun = 12": each word and the number it means. `where` names the file."""
    found: list[tuple[str, int]] = []
    for line in lines:
        word, mark, months = line.rpartition(MONTHS_MARK)
        if not mark or not months.strip().isdecimal():
            raise ValueError(f"{where}: {line!r} must read 'word = months'")
        found.append((word.strip(), int(months)))
    return found


def add_word(lexicon: Lexicon, phrase: str, token: Token) -> None:
    """One phrase, one meaning: a phrase in two places is a mistake in the word files."""
    known = lexicon.get(phrase)
    if known is not None and known != token:
        raise ValueError(f"plan word {phrase!r} means both {known} and {token}: keep one")
    lexicon[phrase] = token


def holds_a_plan_word(phrase: str, plan_words: frozenset[str], language: str) -> bool:
    """Japanese has no spaces, so a plan word is looked for inside the phrase."""
    if language == "ja":
        return any(word in phrase for word in plan_words)
    padded = f" {phrase} "
    return any(f" {word} " in padded for word in plan_words)


@dataclass
class _Loading:
    lexicon: Lexicon
    phrases: list[PlanPhrase]
    clear_names: set[str]

    def add_phrase(self, phrase: str, meaning: PlanPhrase) -> None:
        if meaning not in self.phrases:
            self.phrases.append(meaning)
        add_word(self.lexicon, phrase, Token("plan_topic", self.phrases.index(meaning)))


def _sectioned_lines(language: str, name: str) -> list[tuple[str | None, str]]:
    """Each line of a file with the "[section]" it is under (a topic's case, or a part);
    None before any."""
    detail: str | None = None
    found: list[tuple[str | None, str]] = []
    for line in word_lines(language, name):
        if line.startswith(DETAIL_START) and line.endswith(DETAIL_END):
            detail = line.removeprefix(DETAIL_START).removesuffix(DETAIL_END).strip()
        else:
            found.append((detail, line))
    return found


def _add_topic(
    loading: _Loading, language: str, topic: PlanTopic, plan_words: frozenset[str]
) -> None:
    for detail, line in _sectioned_lines(language, topic.value):
        phrase = line.lstrip(TOPIC_MARKS).strip()
        marks = line[: len(line) - len(line.lstrip(TOPIC_MARKS))]
        meaning = PlanPhrase(
            topic,
            detail,
            needs_company=ACTION_MARK in marks,
            needs_plan_word=PLAN_ONLY_MARK in marks,
            needs_plan_word_or_asking=ASKING_MARK in marks,
            names_the_plan=holds_a_plan_word(phrase, plan_words, language),
        )
        loading.add_phrase(phrase, meaning)


def _add_parts(lexicon: Lexicon, language: str) -> None:
    for part, line in _sectioned_lines(language, "parts"):
        if part not in PARTS:
            raise ValueError(
                f"{language}/parts.txt: {line!r} is under {part!r}, not one of {PARTS}"
            )
        add_word(lexicon, line, Token("plan_part", part))


def _add_numbers(lexicon: Lexicon, language: str) -> None:
    for name, role in NUMBER_FILES.items():
        for word, number in months_words(word_lines(language, name), f"{language}/{name}.txt"):
            add_word(lexicon, word, Token(role, number))


def _add_follow_up(lexicon: Lexicon, line: str) -> None:
    """A follow-up word; one marked "?" also says the message asks (bug 202)."""
    word = line.removeprefix(ASKING_MARK).strip()
    add_word(lexicon, word, Token("plan_follow_up", ASKING if line.startswith(ASKING_MARK) else ""))


def _add_filler(lexicon: Lexicon, line: str) -> None:
    role = FILLER_ROLE_BY_MARK.get(line[:1], "filler")
    add_word(lexicon, line.lstrip(HOW_MUCH_MARK + ASKING_MARK).strip(), Token(role))


def _add_language(loading: _Loading, language: str) -> None:
    _add_numbers(loading.lexicon, language)
    plan_words: set[str] = set()
    for line in word_lines(language, "plan"):
        word = line.removeprefix(CLEAR_NAME_MARK).strip()
        plan_words.add(word)
        if line.startswith(CLEAR_NAME_MARK):
            loading.clear_names.add(word)
        add_word(loading.lexicon, word, Token("plan_word"))
    for line in word_lines(language, "fillers"):
        _add_filler(loading.lexicon, line)
    # Yosan's own things ("akun", "data"): like a plan word beside a topic word, but alone
    # they are not the plan's menu.
    for line in word_lines(language, "things"):
        add_word(loading.lexicon, line, Token("plan_thing"))
    for line in word_lines(language, "money_things"):
        add_word(loading.lexicon, line, Token("plan_thing", MONEY_THING))
    _add_parts(loading.lexicon, language)
    for line in word_lines(language, "no"):
        add_word(loading.lexicon, line, Token("plan_no"))
    for line in word_lines(language, "follow_ups"):
        _add_follow_up(loading.lexicon, line)
    for topic in PlanTopic:
        _add_topic(loading, language, topic, frozenset(plan_words))


def _load() -> _Loading:
    loading = _Loading({}, [], set())
    for name, number in plain_words.COUNT_WORDS.items():
        add_word(loading.lexicon, name, Token("count", number))
    for language in LANGUAGES:
        _add_language(loading, language)
    return loading


_LOADED: Final = _load()
PLAN_LEXICON: Final = _LOADED.lexicon
PLAN_PHRASES: Final = tuple(_LOADED.phrases)
# Phrases that name Yosan's plan beyond doubt: with them, even a message the reader can't
# read gets the menu ("paket pribadi gimana ya kak"), not the model.
CLEAR_NAMES: Final = frozenset(_LOADED.clear_names)


def meaning_of(token: Token) -> PlanPhrase:
    return PLAN_PHRASES[int(token.value)]
