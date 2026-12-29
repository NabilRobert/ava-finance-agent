"""Writes a share of a total or an average (D155), saying what is divided by what: pure.

"Jadi Rp1.707.000 ÷ Rp2.279.000 = 74,9%", "Jadi Rp2.279.000 ÷ 30 hari = rata-rata
Rp75.967 per hari". Each currency apart. A share is in tenths of a percent and never reads
0% or 100% short of the truth: a little reads "<0,1%", nearly all ">99,9%", as the web's
shares do (web/src/lib/shares.ts). An average is rounded to the whole unit; answer.py notes
it as a figure the answer may state, as D122's left-over is.
"""

from dataclasses import dataclass
from typing import Final

from ava.ask.answer_tables import money
from ava.ask.plain_lines import LINES as PLAIN_LINES
from ava.ask.plain_replies import amounts_text
from ava.ask.recipes.lines import LINES as RECIPE_LINES
from ava.ask.recipes.reading import Per, Reading
from ava.ask.recipes.reading_ratio import DAYS_IN_WEEK, units_of
from ava.entries.search import EntrySearch
from ava.metadata.vocabulary import EntryDirection

TENTHS_IN_ALL: Final = 1000  # 100.0%, in tenths of a percent


@dataclass(frozen=True)
class RatioLines:
    share: str  # {heading}, {part}, {whole_subject}, {whole}, {divided}
    divided: str  # {part}, {whole}, {percent}
    average: str  # {heading}, {total}, {divided}
    per: dict[Per, str]  # {total}, {units}, {average}
    joined: str
    decimal_mark: str


LINES: Final[dict[str, RatioLines]] = {
    "id": RatioLines(
        share="{heading}: {part}. Seluruh {whole_subject}: {whole}. Jadi {divided}.",
        divided="{part} ÷ {whole} = {percent}",
        average="{heading}: {total}. Jadi {divided}.",
        per={
            "day": "{total} ÷ {units} hari = rata-rata {average} per hari",
            "week": "{total} ÷ {units} hari, dikali 7 = rata-rata {average} per minggu",
            "month": "{total} ÷ {units} bulan = rata-rata {average} per bulan",
        },
        joined=" dan ",
        decimal_mark=",",
    ),
    "en": RatioLines(
        share="{heading}: {part}. All {whole_subject}: {whole}. So {divided}.",
        divided="{part} ÷ {whole} = {percent}",
        average="{heading}: {total}. So {divided}.",
        per={
            "day": "{total} ÷ {units} days = {average} a day on average",
            "week": "{total} ÷ {units} days, times 7 = {average} a week on average",
            "month": "{total} ÷ {units} months = {average} a month on average",
        },
        joined=" and ",
        decimal_mark=".",
    ),
}


def _rounded(numerator: int, denominator: int) -> int:
    """numerator / denominator to the nearest whole, halves up, in whole numbers only."""
    return (2 * numerator + denominator) // (2 * denominator)


type Shares = dict[str, tuple[int, int]]  # per currency: the part, and the whole


def shares(reading: Reading, part: EntrySearch, whole: EntrySearch) -> Shares | None:
    """The part and the whole per currency the part holds; None when the whole is nothing
    or less, so can't be divided by."""
    found: Shares = {}
    wholes = whole.totals.get(reading.side, {})
    for currency, amount in part.totals.get(reading.side, {}).items():
        of = wholes.get(currency, 0)
        if of <= 0:
            return None
        found[currency] = (amount, of)
    return found or None


def averages(reading: Reading, found: EntrySearch) -> dict[str, int]:
    """Each currency's total over the units, rounded to the whole rupiah or yen."""
    units = units_of(reading)
    times = DAYS_IN_WEEK if reading.per == "week" else 1
    totals = found.totals.get(reading.side, {})
    return {currency: _rounded(total * times, units) for currency, total in totals.items()}


def _percent(part: int, whole: int, lines: RatioLines) -> str:
    """In tenths of a percent; never 0% above nothing, nor 100% short of all of it."""
    tenths = _rounded(part * TENTHS_IN_ALL, whole)
    mark = lines.decimal_mark
    if tenths == 0 and part > 0:
        return f"<0{mark}1%"
    if tenths == TENTHS_IN_ALL and part < whole:
        return f">99{mark}9%"
    return f"{tenths // 10}{mark}{tenths % 10}%"


def write_share(
    reading: Reading, part: EntrySearch, whole: EntrySearch, heading: str, language: str
) -> str:
    """The part, the whole, then each currency's part ÷ whole as a percentage."""
    lines, plain = LINES[language], PLAIN_LINES[language]
    found = shares(reading, part, whole)
    assert found is not None  # answer.py leaves a share that can't be divided to the AI
    said = [
        lines.divided.format(
            part=money(amount, currency),
            whole=money(of, currency),
            percent=_percent(amount, of, lines),
        )
        for currency, (amount, of) in found.items()
    ]
    recipe = RECIPE_LINES[language]
    is_income = reading.side == EntryDirection.INCOME
    return lines.share.format(
        heading=heading,
        part=amounts_text(part.totals.get(reading.side, {}), plain),
        whole_subject=recipe.income if is_income else recipe.spending,
        whole=amounts_text(whole.totals.get(reading.side, {}), plain),
        divided=lines.joined.join(said),
    )


def write_average(reading: Reading, found: EntrySearch, heading: str, language: str) -> str:
    """The total, then each currency's total ÷ the units as an average."""
    assert reading.per is not None  # reading_ratio sets it on every average
    lines = LINES[language]
    totals = found.totals.get(reading.side, {})
    units = units_of(reading)
    said = [
        lines.per[reading.per].format(
            total=money(totals[currency], currency), units=units, average=money(average, currency)
        )
        for currency, average in averages(reading, found).items()
    ]
    total = amounts_text(totals, PLAIN_LINES[language])
    return lines.average.format(heading=heading, total=total, divided=lines.joined.join(said))
