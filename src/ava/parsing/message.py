"""Turns one message into a sure entry, a question, or nothing.

amount.py reads the numbers, and money_numbers.py sets aside the ones that only
label or count something. This module decides which number is the money and
whether the message as a whole is safe to write. Every doubt becomes an
AmbiguousEntry, because asking costs one tap and a wrong amount costs the
person's trust in every total after it (P3).

Several lines in one message (P5) are a Should item and aren't built: several amounts
ask. A date (P6, dates.py) and a time of day (times.py) are read and taken out before the
amounts, so "tgl 16 dec" or "jam 19.30" is never read as money; the caller resolves them
against the person's own today, and uses today and now when the message says neither.

read_message knows yen: an amount marked ¥, yen, 円 or JPY is whole yen, and one
marked Rp or IDR is rupiah. Rupiah shorthand with no mark (25rb, goceng) is
rupiah with is_currency_implied set, so a person whose home is yen is asked to
confirm it. Plain digits have currency None, for the home currency to decide.
parse_message is the same reading for today's callers, which store rupiah only:
it refuses yen as before.
"""

import re
import string
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from ava.parsing.amount import (
    MAX_TEXT_CHARS,
    YEN_SIGNS,
    YEN_WORDS,
    AmbiguityReason,
    Ambiguous,
    Currency,
    FoundAmount,
    clean_text,
    has_foreign_digits,
)
from ava.parsing.dates import SaidDate
from ava.parsing.given_money import is_given_money
from ava.parsing.keywords import (
    COMMAND_WORDS,
    DEFAULT_SPENDING_CATEGORY,
    FOREIGN_CURRENCY_PATTERN,
    MONEY_IN_PATTERN,
    NOT_A_TRANSACTION_PATTERN,
    NUMBER_WORDS,
    OTHER_INCOME_CATEGORY,
    OTHER_INCOME_WORDS,
    PER_ITEM_PATTERN,
    SALARY_CATEGORY,
    SALARY_WORDS,
    SOLD_PATTERN,
    SPENDING_VERBS,
)
from ava.parsing.money_numbers import (
    amounts_that_could_be_money,
    has_per_item_price,
    word_next_to,
)
from ava.parsing.per_item_total import money_named, total_that_fits
from ava.parsing.priced_clause import spends_in_the_priced_clause, without_got_counts
from ava.parsing.sensitive import hide_long_numbers
from ava.parsing.starter_words import starter_category
from ava.parsing.times import SaidTime
from ava.parsing.when import take_out_when

MAX_DESCRIPTION_CHARS: Final = 80  # PR1: the entry keeps a short note, not the message.

WORD_PATTERN: Final = re.compile("[a-z]+")
_GLUED_TIMES_PATTERN: Final = re.compile(r"(?<=[0-9])[x\u00d7](?=[0-9])")
_FOREIGN_CURRENCY: Final = re.compile(FOREIGN_CURRENCY_PATTERN)
_PER_ITEM: Final = re.compile(PER_ITEM_PATTERN)
_NOT_A_TRANSACTION: Final = re.compile(NOT_A_TRANSACTION_PATTERN)
_MONEY_IN: Final = re.compile(f"{MONEY_IN_PATTERN}|{SOLD_PATTERN}")
# Any yen mark in the message, glued to a word or not ("ramen¥1200"), to catch one no amount took.
_YEN_MARK: Final = re.compile(rf"[{YEN_SIGNS}]|(?<![a-z])(?:{YEN_WORDS})(?![a-z])")
_DESCRIPTION_EDGES: Final = string.punctuation + " "
QUESTION_MARKS: Final = ("?", "？")  # the Latin one and the full-width one
# Said before what was bought or paid, they add nothing to its name: "nonton doomsday" is
# "doomsday", "bayar listrik" is "listrik". They still decide the category first.
LEADING_VERBS: Final = frozenset("beli bayar nonton".split())


class Direction(StrEnum):
    SPENDING = "spending"
    INCOME = "income"


@dataclass(frozen=True)
class ParsedEntry:
    """Sure enough to write. `amount_minor` is above 0 and within its currency's maximum.

    It is whole units of `currency`: neither rupiah nor yen has a minor unit in use.
    """

    amount_minor: int
    direction: Direction
    category: str
    description: str
    currency: Currency | None = None  # None: the message names no currency.
    is_currency_implied: bool = False  # Rupiah only by its shorthand: see FoundAmount.
    said_date: SaidDate | None = None  # None: the message names no day, so it's today
    said_time: SaidTime | None = None  # None: no time of day, so it's now

    @property
    def amount_rupiah(self) -> int:
        """The amount for today's callers, which store rupiah only (drafts.py)."""
        if self.currency is Currency.JPY:
            raise ValueError("this entry is in yen: read amount_minor with its currency")
        # No mark counts as rupiah for now; the person's home currency replaces this later.
        return self.amount_minor


@dataclass(frozen=True)
class AmbiguousEntry:
    """Must not be written until the person answers. Everything but the amount is known."""

    ambiguity: Ambiguous
    direction: Direction
    category: str
    description: str
    currency: Currency | None = None  # None: no mark, or the amounts disagree.
    is_currency_implied: bool = False
    said_date: SaidDate | None = None
    said_time: SaidTime | None = None
    # The amounts name different currencies ("rp 50.000 1200"): plain digits and a rupiah
    # mark side by side. Rupiah can settle on rupiah; a yen home must ask (home_currency.py).
    currencies_disagree: bool = False
    # Each amount as written, without the rupiah habit of reading a bare "500" as Rp500.000:
    # the choices for a yen home, where that thousandfold reading means nothing.
    literal_candidates: tuple[int, ...] = ()


def _candidates_of(amounts: list[FoundAmount]) -> tuple[int, ...]:
    candidates: list[int] = []
    for amount in amounts:
        readings = (amount.value,) if isinstance(amount.value, int) else amount.value.candidates
        candidates.extend(readings)
    return tuple(candidates)


def _literal_candidates_of(amounts: list[FoundAmount]) -> tuple[int, ...]:
    """Each amount as written: a bare small number is itself, not also its thousandfold."""
    candidates: list[int] = []
    for amount in amounts:
        value = amount.value
        if isinstance(value, int):
            candidates.append(value)
        elif value.reason is AmbiguityReason.BELOW_MIN_UNITLESS:
            candidates.append(value.candidates[0])
        else:
            candidates.extend(value.candidates)
    return tuple(candidates)


def _touches_number_word(amount: FoundAmount, cleaned: str) -> bool:
    """True for "seribu lima ratus": the amount is only part of a spelled-out number."""
    word_before, word_after = word_next_to(amount, cleaned)
    return word_before in NUMBER_WORDS or word_after in NUMBER_WORDS


def _currency_doubt(cleaned: str, money: list[FoundAmount]) -> Ambiguous | None:
    """Refuses a currency Ava doesn't read, and a yen mark that sits on no amount."""
    if _FOREIGN_CURRENCY.search(cleaned):
        return Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)
    has_amount_not_in_yen = any(amount.currency is not Currency.JPY for amount in money)
    if _YEN_MARK.search(cleaned) and has_amount_not_in_yen:
        return Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)
    return None


def _currency_of(money: list[FoundAmount]) -> tuple[Currency | None, bool]:
    """The one currency the amounts name, or None if they name none or disagree.

    The second value is True when no amount wrote the currency down, only implied it.
    """
    currencies = {amount.currency for amount in money}
    currency = currencies.pop() if len(currencies) == 1 else None
    is_implied = currency is not None and all(amount.is_currency_implied for amount in money)
    return currency, is_implied


def _judge_money(cleaned: str, money: list[FoundAmount]) -> int | Ambiguous:
    """Settles the amount of a message with at least one candidate, or says why it can't."""
    currency_doubt = _currency_doubt(cleaned, money)
    if currency_doubt is not None:
        return currency_doubt
    if has_per_item_price(cleaned, _PER_ITEM):
        total = total_that_fits(cleaned, money)
        return Ambiguous(AmbiguityReason.PER_ITEM_PRICE) if total is None else total.value
    if len(money) > 1:
        return Ambiguous(AmbiguityReason.SEVERAL_AMOUNTS, _candidates_of(money))
    only_amount = money[0]
    if _touches_number_word(only_amount, cleaned):
        return Ambiguous(AmbiguityReason.SPELLED_NUMBER, _candidates_of(money))
    if isinstance(only_amount.value, int) and _NOT_A_TRANSACTION.search(cleaned):
        return Ambiguous(AmbiguityReason.NOT_A_TRANSACTION, (only_amount.value,))
    return only_amount.value


def _read_direction(words: list[str], cleaned: str) -> Direction:
    """P4: income by keyword, spending otherwise. The reply always says which it was."""
    words = without_got_counts(words, cleaned)
    has_spending_verb = not SPENDING_VERBS.isdisjoint(words)
    has_income_word = (
        not (SALARY_WORDS.isdisjoint(words) and OTHER_INCOME_WORDS.isdisjoint(words))
        or _MONEY_IN.search(cleaned) is not None
    )
    if has_income_word and not has_spending_verb and "terima kasih" not in cleaned:
        return Direction.INCOME
    return Direction.SPENDING


def _side_of_the_priced_clause(cleaned: str, amount: FoundAmount) -> Direction:
    """Income, unless the amount's own clause names something bought (bug 234)."""
    if spends_in_the_priced_clause(cleaned, amount):
        return Direction.SPENDING
    return Direction.INCOME


def read_category(description: str, direction: Direction) -> str:
    """C2: income by its salary words; spending by the starter lists' longest phrase in the
    description (D123). No match means Lainnya."""
    if direction is Direction.INCOME:
        words = WORD_PATTERN.findall(description)
        return OTHER_INCOME_CATEGORY if SALARY_WORDS.isdisjoint(words) else SALARY_CATEGORY
    return starter_category(description) or DEFAULT_SPENDING_CATEGORY


def _without_amounts(cleaned: str, money: list[FoundAmount]) -> str:
    pieces: list[str] = []
    position = 0
    for amount in money:
        pieces.append(cleaned[position : amount.start])
        position = amount.end
    pieces.append(cleaned[position:])
    return " ".join(" ".join(pieces).split())


def _describe(cleaned: str, money: list[FoundAmount]) -> str:
    """The message without its amounts, which is all the entry keeps of the text (PR1)."""
    description = _without_amounts(cleaned, money).strip(_DESCRIPTION_EDGES)
    return hide_long_numbers(description)[:MAX_DESCRIPTION_CHARS]


def name_from(description: str) -> str:
    """The entry's name: the description without a leading verb, unless that's all of it.
    The category is chosen from the whole description, verb included."""
    first, _, rest = description.partition(" ")
    return rest if first in LEADING_VERBS and rest else description


@dataclass(frozen=True)
class NameReading:
    """A name typed on its own, after a bare amount (D112): what is kept of it, the side
    its words say (spending unless an income word says otherwise), and the day and time it
    writes ("kopi kemarin"), taken out of the name as read_message takes them out."""

    description: str
    direction: Direction
    said_date: SaidDate | None = None  # None: the name says no day
    said_time: SaidTime | None = None  # None: the name says no time of day


def read_name(text: str) -> NameReading | None:
    """A message with no amount, read as a name. None when it can't be one: no letters, a
    question ("...?"), or longer than any message is read."""
    cleaned = clean_text(text)
    if len(cleaned) > MAX_TEXT_CHARS or cleaned.endswith(QUESTION_MARKS):
        return None
    cleaned, said_date, said_time = take_out_when(cleaned)
    description = _describe(cleaned, [])
    if not any(character.isalpha() for character in description):
        return None
    words = WORD_PATTERN.findall(description)
    is_given = is_given_money(cleaned)
    direction = Direction.INCOME if is_given else _read_direction(words, cleaned)
    return NameReading(description, direction, said_date, said_time)


def read_message(text: str) -> ParsedEntry | AmbiguousEntry | None:
    """Reads a message, rupiah or yen. None means the rules found nothing to log."""
    cleaned = clean_text(text)
    if not cleaned or len(cleaned) > MAX_TEXT_CHARS or cleaned.split()[0] in COMMAND_WORDS:
        return None
    cleaned, said_date, said_time = take_out_when(_GLUED_TIMES_PATTERN.sub(" x ", cleaned))
    money = amounts_that_could_be_money(cleaned)
    if has_foreign_digits(cleaned):
        verdict = Ambiguous(AmbiguityReason.FOREIGN_DIGITS)
    elif money:
        verdict = _judge_money(cleaned, money)
    else:
        return None
    description = _describe(cleaned, money)
    words = WORD_PATTERN.findall(description)
    if is_given_money(_without_amounts(cleaned, money)):
        direction = Direction.INCOME
    else:
        direction = _read_direction(words, cleaned)
        if direction is Direction.INCOME and len(money) == 1:
            direction = _side_of_the_priced_clause(cleaned, money[0])
    category = read_category(description, direction)
    currency, is_currency_implied = _currency_of(money_named(cleaned, money))
    shared = (direction, category, description, currency, is_currency_implied)
    if isinstance(verdict, Ambiguous):
        return AmbiguousEntry(
            verdict,
            *shared,
            said_date,
            said_time,
            currencies_disagree=len({amount.currency for amount in money}) > 1,
            literal_candidates=_literal_candidates_of(money),
        )
    return ParsedEntry(verdict, *shared, said_date, said_time)


def _is_about_yen(result: ParsedEntry | AmbiguousEntry) -> bool:
    """True for a yen amount, and for a message whose currency is unclear because of a yen mark."""
    if result.currency is Currency.JPY:
        return True
    is_unclear = isinstance(result, AmbiguousEntry)
    return is_unclear and result.ambiguity.reason is AmbiguityReason.UNCLEAR_CURRENCY


def parse_message(text: str) -> ParsedEntry | AmbiguousEntry | None:
    """read_message for today's callers, which store rupiah only (drafts.py, gate G2).

    Anything about yen is refused as a foreign currency, as before yen was read.
    An amount with no mark keeps currency None and is stored as rupiah; the
    person's home currency replaces that later.
    """
    result = read_message(text)
    if result is None or not _is_about_yen(result):
        return result
    refusal = Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)
    return AmbiguousEntry(refusal, result.direction, result.category, result.description)
