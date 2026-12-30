"""Reads an entries question into at most three readings, each a recipe (D155): pure code.

The question is cut into pieces with roles (ask/plain_tokens.py: pieces_of, with the lexicon
of reading_words.py):
- what is asked: a total ("berapa"), how many times ("berapa kali"), the biggest
  ("terbesar"), the last time ("terakhir"), or a list ("daftar");
- what it is about: a category, or names (words no table knows, reading_names.py);
- when: a period, every date ("selama ini"), or none, which means this month
  (unnamed_periods.py) and is said in the answer;
- the side: spending unless income is named.

A word that changes what is asked and that no block does ("selain", "belum", "lebih dari",
"rata-rata", "kenapa"), a word of another topic ("emas", "paket"), or a part that doesn't
fit, and there is no reading: the AI answers, as today. Readings differ only where a word
has two meanings ("belanja", "makan siang"); answer.py answers only if they agree, and only
with names the owner's entries hold.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Final, Literal

from ava.ask.plain_periods import Period
from ava.ask.plain_reader import period_of_tokens
from ava.ask.plain_tokens import Role, Token, pieces_of
from ava.ask.plain_words import DEFAULT_COUNT, DEFAULT_PLURAL_COUNT, INCOME_CATEGORIES, MAX_COUNT
from ava.ask.recipes.blocks import Entries, Only, Recipe, Step, Top, Total
from ava.ask.recipes.reading_names import Names, names_of
from ava.ask.recipes.reading_words import names_for, recipe_lexicon
from ava.ask.recipes.unnamed_periods import QuestionKind, period_when_none_named
from ava.metadata.vocabulary import EntryDirection

type Per = Literal["day", "week", "month"]
type Asking = Literal["total", "count", "biggest", "last", "list", "compare", "share", "average"]

MAX_READINGS: Final = 3  # the brief's "best three", kept to the end
LIST_ROWS: Final = 10  # a list shows the 10 newest, and says how many there are
NEVER_READ: Final[frozenset[Role]] = frozenset({"changer", "elsewhere"})
PERIOD_ROLES: Final[frozenset[Role]] = frozenset({"period", "month", "year"})
ASKING_BY_ROLE: Final[dict[Role, Asking]] = {
    "asks_last": "last",
    "asks_count": "count",
    "list": "list",
}
SIDE_BY_MEASURE: Final[dict[str, EntryDirection]] = {
    "spending": EntryDirection.SPENDING,
    "income": EntryDirection.INCOME,
}
ASKING_WORDS: Final[frozenset[Role]] = frozenset({"how_much", "total"})
MEASURE_ROLES: Final[frozenset[Role]] = frozenset({"measure", "maybe_measure"})


@dataclass(frozen=True)
class Reading:
    """One way to read the question, as the recipe it stands for."""

    asking: Asking
    side: EntryDirection
    period: Period | None  # None: every date
    is_period_assumed: bool = False  # no period named: this month, said in the answer
    names: tuple[str, ...] = ()  # as typed; recipe() adds the others of each group
    category: str | None = None
    count: int = 1  # how many, for the biggest and a list
    # For "compare" (reading_compare.py): the other period, None for any other reading, and
    # whether it was cut to the same days as a running one ("1-30 November" for this month).
    compared_with: Period | None = None
    is_same_days: bool = False
    # For "average" (reading_ratio.py): what it is per; None for any other reading.
    per: Per | None = None

    def recipe(self) -> Recipe:
        steps: list[Step] = [Entries(self.period, self.side)]
        if self.names:
            every_name = (name for typed in self.names for name in names_for(typed))
            steps.append(Only("name", tuple(dict.fromkeys(every_name))))
        if self.category is not None:
            steps.append(Only("category", (self.category,)))
        steps.append(self._last_step())
        return tuple(steps)

    def _last_step(self) -> Step:
        match self.asking:
            case "total" | "count" | "compare" | "share" | "average":
                return Total()
            case "biggest":
                return Top(self.count)
            case "last":
                return Top(1, "newest")
            case "list":
                return Top(self.count, "newest")

    def second_total(self) -> "Reading | None":
        """The second total some readings need: a comparison's other period, a share's
        whole (the side's total over the same period); None for any other reading."""
        if self.asking == "compare" and self.compared_with is not None:
            return replace(self, period=self.compared_with, compared_with=None, is_same_days=False)
        if self.asking == "share":
            return replace(self, asking="total", names=(), category=None)
        return None

    def over_every_date(self) -> "Reading":
        """The same, over every date: for "semua", and to see if anything came earlier."""
        return replace(self, period=None, is_period_assumed=False)


@dataclass(frozen=True)
class RecipeAsked:
    """Who asks, as far as reading goes (as plain_reader.Asked)."""

    today: date
    own_categories: Iterable[str] = ()
    own_income_categories: Iterable[str] = ()
    is_business: bool = False
    # A question naming no period may lean on the last turn's: then it isn't read.
    has_earlier_turns: bool = False


@dataclass(frozen=True)
class Parts:
    roles: Counter[Role]
    measures: frozenset[str]
    categories: tuple[str, ...]
    counts: tuple[int, ...]
    periods: tuple[Token, ...]
    names: Names
    is_plural: bool
    is_spending_or_belanja: bool  # "belanja": the category, or any spending


def parts_of(pieces: Sequence[Token], names: Names) -> Parts:
    return Parts(
        roles=Counter(piece.role for piece in pieces),
        measures=frozenset(str(p.value) for p in pieces if p.role in MEASURE_ROLES),
        categories=tuple(dict.fromkeys(str(p.value) for p in pieces if p.role == "category")),
        counts=tuple(int(p.value) for p in pieces if p.role == "count"),
        periods=tuple(p for p in pieces if p.role in PERIOD_ROLES),
        names=names,
        is_plural=any(piece.is_plural for piece in pieces),
        is_spending_or_belanja=any(p.role == "ambiguous" and p.value for p in pieces),
    )


def is_readable(parts: Parts, pieces: Sequence[Token], asked: RecipeAsked) -> bool:
    """No word that changes the meaning or names another topic, nothing ambiguous but
    "belanja", the business named only in its own chat, a two-meaning word only beside an
    asking word, money only beside what it measures."""
    if any(parts.roles[role] for role in NEVER_READ):
        return False
    if any(piece.role == "ambiguous" and not piece.value for piece in pieces):
        return False
    if parts.roles["business"] and not asked.is_business:
        return False
    if parts.roles["maybe_measure"] and not any(parts.roles[role] for role in ASKING_WORDS):
        return False  # "kopi habis": the coffee ran out, unless "berapa" asks
    has_subject = bool(parts.measures or parts.categories or parts.names.names)
    return has_subject or not parts.roles["money"]


def _asking(parts: Parts) -> Asking | None:
    """What the question asks; None for two things at once, or a date asked of anything
    but the last time ("kapan beli kopi")."""
    asked: list[Asking] = [a for role, a in ASKING_BY_ROLE.items() if parts.roles[role]]
    if "biggest" in parts.measures:
        asked.append("biggest")
    if parts.roles["asks_when"] and asked != ["last"]:
        return None
    if len(asked) > 1:
        return None
    if asked:
        return asked[0]
    asks_at_all = any(parts.roles[role] for role in ASKING_WORDS) or parts.measures
    return "total" if asks_at_all or parts.periods else None


def _side(parts: Parts, asked: RecipeAsked) -> EntryDirection | None:
    """Spending unless income is named, or the category is income's; None for both sides,
    a measure no recipe does ("sisa", "per kategori"), or a side the category isn't on."""
    others = parts.measures - set(SIDE_BY_MEASURE) - {"biggest"}
    sides = {SIDE_BY_MEASURE[m] for m in parts.measures if m in SIDE_BY_MEASURE}
    if others or len(sides) > 1:
        return None
    income = INCOME_CATEGORIES | frozenset(asked.own_income_categories)
    is_income_category = bool(parts.categories) and parts.categories[0] in income
    if is_income_category and sides == {EntryDirection.SPENDING}:
        return None  # "habis gajian": after payday, not the Gaji category
    if is_income_category or sides == {EntryDirection.INCOME}:
        return EntryDirection.INCOME
    return EntryDirection.SPENDING


def kind_of(asking: Asking, parts: Parts) -> QuestionKind:
    match asking:
        case "last":
            return "last_time"
        case "biggest" | "list":
            return asking
        case _:
            if parts.names.names:
                return "named_total"
            return "category_total" if parts.categories else "spending_total"


def _period(parts: Parts, asking: Asking, asked: RecipeAsked) -> tuple[Period | None, bool] | None:
    """The period and whether it was assumed; None when it can't be read, or when none is
    named after earlier turns, which may have named one."""
    every_date = bool(parts.roles["every_date"])
    if parts.periods:
        period = None if every_date else period_of_tokens(parts.periods, asked.today)
        return None if period is None else (period, False)
    if every_date:
        return None, False
    if asking == "last":
        return None, False  # the last time may be months ago
    if asked.has_earlier_turns:
        return None
    assumed = period_when_none_named(kind_of(asking, parts), asked.today)
    return assumed, assumed is not None


def count_of(parts: Parts, asking: Asking) -> int | None:
    """How many: only for the biggest and a list, at most the entries table's 10."""
    if len(parts.counts) > 1 or (parts.counts and asking not in ("biggest", "list")):
        return None
    if asking == "list":
        count = parts.counts[0] if parts.counts else LIST_ROWS
    else:
        unsaid = DEFAULT_PLURAL_COUNT if parts.is_plural else DEFAULT_COUNT
        count = parts.counts[0] if parts.counts else unsaid
    return count if 1 <= count <= MAX_COUNT else None


def reading_of(parts: Parts, asking: Asking, asked: RecipeAsked) -> Reading | None:
    side = _side(parts, asked)
    period = _period(parts, asking, asked)
    count = count_of(parts, asking)
    if side is None or period is None or count is None or len(parts.categories) > 1:
        return None
    category = parts.categories[0] if parts.categories else None
    has_subject = parts.names.names or category or parts.measures
    if not has_subject and (asking in ("total", "count") or asked.has_earlier_turns):
        # "berapa?" is unclear to a person too; after earlier turns, "yg terakhir kapan?"
        # leans on the last turn's subject, so it is read as a follow-up (follow_ups.py).
        return None
    when, is_assumed = period
    return Reading(asking, side, when, is_assumed, parts.names.names, category, count)


def _alternatives(reading: Reading, parts: Parts) -> tuple[Reading, ...]:
    """The reading, and the others a word with two meanings allows."""
    readings = [reading]
    if parts.is_spending_or_belanja and reading.category is None:
        readings.append(replace(reading, category="Belanja"))
    joined = parts.names.joined_with_category
    if joined is not None and reading.category is not None:
        readings.append(replace(reading, category=None, names=(joined,)))
    return tuple(readings[:MAX_READINGS])


@dataclass(frozen=True)
class Read:
    """The question's pieces, and its readings, the likeliest first (none: not sure)."""

    pieces: tuple[Token, ...]
    readings: tuple[Reading, ...]


def read_recipes(question: str, asked: RecipeAsked) -> Read:
    """The question read; checks.py checks each reading again before any is answered."""
    pieces = tuple(pieces_of(question, recipe_lexicon(asked.own_categories)))
    names = names_of(pieces)
    if names is None:
        return Read(pieces, ())
    parts = parts_of(pieces, names)
    asking = _asking(parts) if is_readable(parts, pieces, asked) else None
    reading = None if asking is None else reading_of(parts, asking, asked)
    return Read(pieces, () if reading is None else _alternatives(reading, parts))
