"""What is left of a search's money: income less spending, per currency (D122, bug 144).

Asked "sisa bulan ini", the model had only the income and spending totals, subtracted them
itself and got it wildly wrong. So the entries tool works it out in code, from the totals
it already sums over every matching entry, and the model quotes it.

Only for a search that no name or category narrows: what is "left" of the Makan entries
means nothing, and a figure there would mislead. A currency with spending but no income in
the search has no left-over figure: it is listed as having no income noted, so the answer
says so instead of a bare minus.
"""

from typing import TypedDict

from ava.metadata.vocabulary import EntryDirection


class LeftOver(TypedDict):
    """The tool's left_over, in whole units of each currency, as the model sees it."""

    # Income less spending, for each currency with income noted; below zero when more went out.
    left_minor_units: dict[str, int]
    # Currencies with spending but no income in these entries: no figure is given for them.
    no_income_noted: list[str]


def left_over_of(totals: dict[str, dict[str, int]]) -> LeftOver:
    """From a search's totals per direction and currency (entries/search.py: DirectionTotals)."""
    income = totals.get(EntryDirection.INCOME, {})
    spending = totals.get(EntryDirection.SPENDING, {})
    left: dict[str, int] = {}
    for currency in sorted(income):
        left[currency] = income[currency] - spending.get(currency, 0)
    no_income = [currency for currency in sorted(spending) if currency not in income]
    return {"left_minor_units": left, "no_income_noted": no_income}
