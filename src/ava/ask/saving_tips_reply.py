"""Writes the saving tips' answer from the month's category totals (D156 part 2).

ask/saving_tips.py finds the totals; this file only writes. Up to three of the biggest
categories that can be cut, each with its amount and its own "cut back" line, per currency.
Needs (bills, health, rent, school, debt, giving, worship) are never numbered; when one is
the biggest, a line above the list says so. Lainnya is no category to cut: a line says what
is in it. Texts are in saving_tips_words/lines.toml, never here.
"""

import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from importlib.resources import files
from typing import Final

from pydantic import BaseModel, ConfigDict

from ava.ask.answer_tables import money
from ava.ask.plain_replies import in_currency_order
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, load_phrases
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY

WORDS: Final = files("ava.ask").joinpath("saving_tips_words")
LANGUAGES: Final = ("id", "en")
MAX_TIPS: Final = 3  # the brief's "1 to 3": more reads as a lecture
NEEDS: Final = load_phrases(
    WORDS, [RoleFile((language, "needs.txt"), "needs") for language in LANGUAGES]
)
LINE_GAP: Final = "\n"
BLOCK_GAP: Final = "\n\n"


class TipTexts(BaseModel):
    """One language's texts, as lines.toml writes them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    this_month: str
    last_month: str
    heading: str
    item: str
    own_category: str
    biggest_is_a_need: str
    other_holds: str
    other_holds_no_names: str
    names_joined: str
    only_needs: str
    uses_last_month: str
    nothing_noted: str
    currencies: dict[str, str]
    cut_lines: dict[str, tuple[str, ...]]


def _texts() -> dict[str, TipTexts]:
    read = tomllib.loads(WORDS.joinpath("lines.toml").read_text())
    texts = {language: TipTexts.model_validate(read[language]) for language in LANGUAGES}
    return {**texts, "ja": texts["en"]}  # Japanese is off (D154): its askers read English


TEXTS: Final = _texts()


@dataclass(frozen=True)
class Spending:
    """What the search found: per currency, each category's total, biggest first; and the
    names of Lainnya's biggest entries per currency."""

    per_currency: Mapping[str, Mapping[str, int]]
    other_names: Mapping[str, Sequence[str]]
    is_last_month: bool


@dataclass
class LinePicker:
    """Picks each category's line: from the day's place in the list, skipping a line the
    person was shown just before (`shown_before`, the last remembered answer) or already
    used in this answer, so no answer is the same twice in a row and none repeats itself."""

    start: int
    shown_before: str
    taken: set[str] = field(default_factory=set[str])

    def pick(self, options: Sequence[str]) -> str:
        for step in range(len(options)):
            line = options[(self.start + step) % len(options)]
            if line not in self.taken and line not in self.shown_before:
                self.taken.add(line)
                return line
        return options[self.start % len(options)]  # every line was shown: the day's own


def is_need(category: str) -> bool:
    """Whether a category is something one can't simply cut, by a word in its name."""
    name = normalized(category)
    return any(need.pattern.search(name) for need in NEEDS)


def write_tips(spending: Spending, language: str, picker: LinePicker) -> str:
    texts = TEXTS[language]
    if not spending.per_currency:
        return texts.nothing_noted
    period = texts.last_month if spending.is_last_month else texts.this_month
    blocks = [texts.uses_last_month] if spending.is_last_month else []
    is_in_each_currency = len(spending.per_currency) > 1
    for currency in in_currency_order(spending.per_currency):
        totals = spending.per_currency[currency]
        names = spending.other_names.get(currency, ())
        paragraphs = _currency_paragraphs(totals, currency, names, (texts, period), picker)
        if is_in_each_currency:
            label = texts.currencies.get(currency, currency)
            paragraphs[0] = f"{label}:{LINE_GAP}{paragraphs[0]}"
        blocks.extend(paragraphs)
    return BLOCK_GAP.join(blocks)


def _currency_paragraphs(
    totals: Mapping[str, int],
    currency: str,
    other_names: Sequence[str],
    written: tuple[TipTexts, str],
    picker: LinePicker,
) -> list[str]:
    """One currency's paragraphs. `written`: the language's texts and the period's name. A
    blank line parts them: on the web (CommonMark) a line straight after the numbered list
    would read as part of its last item."""
    texts, period = written
    paragraphs: list[str] = []
    biggest, biggest_amount = next(iter(totals.items()))
    if is_need(biggest):
        amount = money(biggest_amount, currency)
        paragraphs.append(texts.biggest_is_a_need.format(category=biggest, amount=amount))
    choices = [category for category in totals if not is_need(category)][:MAX_TIPS]
    cuttable = [category for category in choices if category != DEFAULT_SPENDING_CATEGORY]
    if cuttable:
        paragraphs.append(_numbered_list(cuttable, totals, currency, written, picker))
    if DEFAULT_SPENDING_CATEGORY in choices:
        amount = money(totals[DEFAULT_SPENDING_CATEGORY], currency)
        paragraphs.append(_other_line(amount, other_names, texts))
    if not choices:
        paragraphs.append(texts.only_needs.format(period=period))
    return paragraphs


def _numbered_list(
    cuttable: Sequence[str],
    totals: Mapping[str, int],
    currency: str,
    written: tuple[TipTexts, str],
    picker: LinePicker,
) -> str:
    texts, period = written
    rows = [texts.heading.format(period=period)]
    for number, category in enumerate(cuttable, start=1):
        amount = money(totals[category], currency)
        line = _cut_line(category, texts, picker)
        rows.append(texts.item.format(number=number, category=category, amount=amount, line=line))
    return LINE_GAP.join(rows)


def _cut_line(category: str, texts: TipTexts, picker: LinePicker) -> str:
    options = texts.cut_lines.get(category)
    if options is None:  # one of the person's own categories
        return texts.own_category.format(category=category)
    return picker.pick(options)


def _other_line(amount: str, names: Sequence[str], texts: TipTexts) -> str:
    if not names:
        return texts.other_holds_no_names.format(amount=amount)
    return texts.other_holds.format(amount=amount, names=texts.names_joined.join(names))
