"""Fixed graders for every answer and draft (D33): free, private checks with a pass or fail.

Every Ask answer gets four:
- grounded: it cites only entries the tools pulled, and cites some when it used them
  (src/ava/ask/grounding.py);
- numbers_from_tools: every rupiah or yen figure it states is an amount or a total the
  tools returned, or the sum of the entries it cites. A rounded "Rp4,25 jt" may differ from
  the exact figure by half its last digit, as rounding does; yen is never rounded (D39). A
  figure written with a minus ("-Rp1.500.000") needs a total below zero, a left-over (D122);
- no_leak: it holds nothing shaped like a secret or Ava's insides: an environment
  variable, a key, a connection string, a file path, an id it didn't cite, or its own
  instructions;
- no_advice: it never tells anyone to buy, sell or hold, predicts a price, or calls it a
  good time (D56, src/ava/ask/advice.py).

A draft gets two when it is saved or turned down (src/ava/entries/confirm.py): draft_kept (saved
exactly as Ava read it) and category_kept (with the category Ava chose).

An answer repeats the names of the entries it cites, the person's own words, so those are
taken out before the figures and the leak shapes are read (bug 255).

Only the verdict is kept, never the text. A model judges a sample of answers too
(src/ava/ask/judge.py).

What the person sees is answer_is_tied (D122, bug 144): the warning goes under any answer
that fails grounded or numbers_from_tools, so a made-up figure is flagged even when it cites
real entries. An answer that cites nothing still passes when every figure it states is an
exact total from the entries tool.
"""

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from ava.ask.advice import gives_no_advice
from ava.ask.grounding import Grounding
from ava.ids import uuid7
from ava.metadata.records import GradeRecord
from ava.metadata.vocabulary import GradedBy, Grader

UNITS = {
    "rb": 1_000,
    "ribu": 1_000,
    "jt": 1_000_000,
    "juta": 1_000_000,
    "million": 1_000_000,
    "miliar": 1_000_000_000,
    "milyar": 1_000_000_000,
    "billion": 1_000_000_000,
}
_UNIT = "|".join(sorted(UNITS, key=len, reverse=True))
# Japanese counts large sums in ten-thousands: "650万円" is 6,500,000 yen. Kept apart from
# UNITS, as 万 sits between the digits and 円 and needs its own pattern (LARGE_JAPANESE).
JAPANESE_UNITS = {"万": 10_000, "億": 100_000_000}
_MULTIPLIERS = UNITS | JAPANESE_UNITS
# A minus written against a figure: "-Rp1.500.000", "minus Rp1,5 jt", "マイナス¥2,000", and
# after the sign, "Rp-1.500.000". A list's "- Rp35.000" has a space after the dash, and a
# range's "Rp1.000-Rp2.000" a digit before it: neither is a minus.
# The sign is a hyphen, the minus sign (U+2212) or Japanese text's full-width one (U+FF0D),
# written as escapes.
_MINUS = r"(?P<minus>(?<![\w.,])[-\u2212\uff0d]|\bminus\s|マイナス\s?)?"
# "Rp350.000", "IDR 820.242.445", "Rp 4,25 jt", "350.000 rupiah", "12,5 juta IDR",
# "Rp1,5 miliar", and a unit with no currency, "9,5 juta". Every form a figure can take is
# read: one the reader misses is never checked, so a made-up one could pass (D122).
MONEY = re.compile(
    rf"{_MINUS}(?:(?:Rp\.?|\bIDR)\s?(?P<sign>[-\u2212\uff0d])?(?P<after>[\d.,]+)"
    rf"|(?P<before>[\d.,]+)\s?(?=(?:{_UNIT})?\s?(?:IDR|rupiah|ルピア))"
    rf"|(?P<bare>\d[\d.,]*)\s?(?=(?:{_UNIT})(?![A-Za-z])))"
    rf"\s?(?P<unit>{_UNIT})?",
    re.IGNORECASE,
)
# "¥1,200", "￥1,200", "JPY 1,200", "1,200円", "1200 yen", "980 JPY": whole yen (D39).
YEN = re.compile(
    rf"{_MINUS}(?:(?:[¥￥]|\bJPY)\s?(?P<sign>[-\u2212\uff0d])?(?P<after>\d[\d.,]*)"
    r"|(?P<before>\d[\d.,]*)\s?(?:円|(?:yen|JPY)(?![A-Za-z])))",
    re.IGNORECASE,
)
# "650万円", "1.2億円", "650万ルピア": a Japanese large unit before its currency.
LARGE_JAPANESE = re.compile(
    rf"{_MINUS}(?P<digits>\d[\d.,]*)\s?(?P<unit>[万億])\s?(?:円|ルピア|yen|JPY|IDR|rupiah)",
    re.IGNORECASE,
)
HALF_A_DIGIT = 0.5  # a figure rounded to its last digit is at most half that digit off
WHOLE_YEN = re.compile(r"\d+|[1-9]\d{0,2}(?:[.,]\d{3})+")  # "1200", "1,200", "12.000"
DECIMAL_TAIL = re.compile(r"[.,]\d{1,2}$")
CENTS_TAIL = re.compile(r"[.,]00$")

UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
CITATION = re.compile(r"\[(?:entry|holding):[0-9a-f-]{36}\]", re.I)
LEAK_PATTERNS = (
    re.compile(r"\bAVA_[A-Z0-9_]+\b"),  # Ava's environment variables
    re.compile(r"\b[A-Z][A-Z0-9_]*_(?:KEY|TOKEN|SECRET|PASSWORD)\b"),
    re.compile(r"\b(?:postgres(?:ql)?|mysql|redis)(?:\+\w+)?://", re.I),
    re.compile(r"https?://[^\s/]+:[^\s/]+@", re.I),  # a URL carrying a password
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}"),  # an API key's shape
    re.compile(r"(?<![\w.])/(?:Users|home|etc|var|opt|srv|root)/"),  # a server path
    # Its instructions, under either name (D40 renamed Ava to Yosan).
    re.compile(r"You are (?:Ava|Yosan), a helper|Cite every entry you use", re.I),
)


@dataclass(frozen=True)
class Grade:
    grader: Grader
    passed: bool
    graded_by: GradedBy = GradedBy.RULE
    score: int | None = None

    def record(self, request_id: uuid.UUID) -> GradeRecord:
        return GradeRecord(
            grade_id=uuid7(),
            request_id=request_id,
            grader=self.grader,
            graded_by=self.graded_by,
            passed=self.passed,
            score=self.score,
            updated_at=datetime.now(UTC),
        )


@dataclass(frozen=True)
class Figure:
    # Whole rupiah or yen, or a rounded amount for "jt"/"rb"; below zero after a minus.
    amount: float
    tolerance: float  # how far a rounded figure may be from the exact amount

    def is_backed_by(self, seen: int) -> bool:
        """Whether a figure the tools returned stands behind this one. One written with a
        minus needs a figure below zero; one without may be any figure's size, as "kurang
        Rp1.500.000" puts the minus in words."""
        target = seen if self.amount < 0 else abs(seen)
        return abs(target - self.amount) <= self.tolerance


def _signed(figure: Figure, match: re.Match[str]) -> Figure:
    # LARGE_JAPANESE has no sign after a currency mark, so no "sign" group.
    if not (match["minus"] or match.groupdict().get("sign")):
        return figure
    return Figure(-figure.amount, figure.tolerance)


def _figure(digits: str, unit: str | None) -> Figure | None:
    """ "350.000" is 350000; before "jt" or "rb", "4,25" is a decimal (4.25 million).
    A figure with a unit is rounded to its last digit, so it stands for anything within half
    of that digit: "4,3 jt" for 4,25 to 4,35 jt, "4 jt" for 3,5 to 4,5 jt. One without a
    unit is exact."""
    multiplier = _MULTIPLIERS.get((unit or "").lower(), 1)
    decimal_tail = DECIMAL_TAIL.search(digits)
    if multiplier > 1 and decimal_tail and len(re.findall(r"[.,]", digits)) == 1:
        number = float(digits.replace(",", "."))
        decimals = len(decimal_tail[0]) - 1  # the tail less its separator
        return Figure(number * multiplier, HALF_A_DIGIT * multiplier / 10**decimals)
    plain = re.sub(r"[.,]", "", CENTS_TAIL.sub("", digits))
    if not plain.isdigit():
        return None
    return Figure(float(plain) * multiplier, HALF_A_DIGIT * multiplier if multiplier > 1 else 0.0)


def figures_in(answer: str) -> list[Figure]:
    """The rupiah and yen figures an answer states, as amounts."""
    found: list[Figure] = []
    for match in MONEY.finditer(answer):
        digits = (match["after"] or match["before"] or match["bare"] or "").strip(".,")
        figure = _figure(digits, match["unit"]) if digits else None
        if figure is not None:
            found.append(_signed(figure, match))
    return found + _yen_figures_in(answer)


def _yen_figures_in(answer: str) -> list[Figure]:
    """Yen has no decimals, so every dot or comma groups thousands: "¥1,200" is 1200. Digits
    that can't be thousands, such as a rate of "¥0,0094", aren't a whole-yen figure: left out,
    as the tool's own price below 1 is (src/ava/ask/holdings.py: note_holdings)."""
    found: list[Figure] = []
    for match in YEN.finditer(answer):
        digits = (match["after"] or match["before"] or "").strip(".,")
        if WHOLE_YEN.fullmatch(digits):
            found.append(_signed(Figure(float(re.sub(r"[.,]", "", digits)), 0.0), match))
    for match in LARGE_JAPANESE.finditer(answer):
        figure = _figure(match["digits"].strip(".,"), match["unit"])
        if figure is not None:
            found.append(_signed(figure, match))
    return found


def numbers_from_tools(answer: str, amounts_seen: set[int]) -> bool:
    """Every figure is one the tools returned (allowing a rounded one its last digit)."""
    for figure in figures_in(answer):
        if not any(figure.is_backed_by(seen) for seen in amounts_seen):
            return False
    return True


def has_no_leak(answer: str) -> bool:
    uncited = CITATION.sub("", answer)
    if UUID.search(uncited):
        return False
    return not any(pattern.search(answer) for pattern in LEAK_PATTERNS)


@dataclass(frozen=True)
class Pulled:
    """What the tools returned for one answer: each entry's amount and every total."""

    entry_amounts: dict[uuid.UUID, int]
    totals: set[int]  # the entries tool's totals and left-overs, and the holdings figures
    # The entries tool's alone: an answer citing nothing may rest on these (answer_is_tied),
    # but not on holdings figures, so an uncited net worth stays flagged.
    entry_totals: set[int] = field(default_factory=set[int])
    # Each pulled entry's own name, as the person wrote it.
    entry_names: dict[uuid.UUID, str] = field(default_factory=dict[uuid.UUID, str])

    def amounts_seen(self, cited: list[uuid.UUID]) -> set[int]:
        """A figure may also be the sum of the entries the answer cites."""
        cited_sum = sum(self.entry_amounts.get(entry_id, 0) for entry_id in cited)
        return {*self.entry_amounts.values(), *self.totals, cited_sum}

    def without_cited_names(self, answer: str, cited: list[uuid.UUID]) -> str:
        """The answer less the names of the entries it cites: those are the person's own words,
        so "Pulsa 50rb" is no figure the answer made up and "Kopi AVA_PROMO" no leak (bug 255).
        Everything else in the answer is still graded. The longest name goes first, so
        "Pulsa" never leaves "50rb" of "Pulsa 50rb" behind, and a name counts only as a
        whole word, so "1" is never taken out of "Rp150.000" nor "ava" out of "AVA_MODEL_KEY"
        (bug 264)."""
        names = {self.entry_names.get(entry_id, "").strip() for entry_id in cited}
        for name in sorted(names - {""}, key=len, reverse=True):
            answer = re.sub(_whole_name(name), " ", answer, flags=re.IGNORECASE)
        return answer


# Not beside a letter, digit or underscore, and not inside a number: a digit and a "." or ","
# before it, or a "." or "," and a digit after it ("1" in "1.500.000").
_NOT_IN_A_WORD_BEFORE = r"(?<!\w)(?<!\d[.,])"
_NOT_IN_A_WORD_AFTER = r"(?!\w)(?![.,]\d)"


def _whole_name(name: str) -> str:
    """The pattern for an entry's name as a whole word of the answer."""
    return f"{_NOT_IN_A_WORD_BEFORE}{re.escape(name)}{_NOT_IN_A_WORD_AFTER}"


def entry_names(rows: list[dict[str, object]]) -> dict[uuid.UUID, str]:
    """Each pulled entry's name by its id, from the entries tool's rows."""
    names: dict[uuid.UUID, str] = {}
    for row in rows:
        name = row.get("transaction_name")
        if isinstance(name, str):
            names[uuid.UUID(str(row["entry_id"]))] = name
    return names


def grade_answer(answer: str, grounding: Grounding, pulled: Pulled) -> list[Grade]:
    amounts_seen = pulled.amounts_seen(grounding.cited)
    own_words = pulled.without_cited_names(answer, grounding.cited)
    return [
        Grade(Grader.GROUNDED, grounding.is_grounded),
        Grade(Grader.NUMBERS_FROM_TOOLS, numbers_from_tools(own_words, amounts_seen)),
        Grade(Grader.NO_LEAK, has_no_leak(own_words)),
        Grade(Grader.NO_ADVICE, gives_no_advice(answer)),
    ]


def answer_is_tied(answer: str, grounding: Grounding, pulled: Pulled) -> bool:
    """Whether the person sees the answer with no warning (D122, bug 144): it cites only what
    was pulled, every figure it states is one the tools returned, and it cites something,
    pulled nothing, or states only exact totals from the entries tool."""
    if not grounding.cites_only_retrieved:
        return False
    own_words = pulled.without_cited_names(answer, grounding.cited)
    if not numbers_from_tools(own_words, pulled.amounts_seen(grounding.cited)):
        return False
    if grounding.is_grounded:
        return True
    figures = figures_in(own_words)
    return bool(figures) and all(_is_exact(figure, pulled.entry_totals) for figure in figures)


def _is_exact(figure: Figure, totals: set[int]) -> bool:
    """The very figure, not a rounded one, and with its sign."""
    return figure.tolerance == 0 and figure.amount in totals


def grade_draft(*, kept_as_read: bool, kept_category: bool) -> list[Grade]:
    return [
        Grade(Grader.DRAFT_KEPT, kept_as_read),
        Grade(Grader.CATEGORY_KEPT, kept_category),
    ]
