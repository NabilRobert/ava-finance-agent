"""The sentences of D125's plain answers, in each language Yosan answers in (D41).

Every answer starts by saying how the question was read: the measure, the category if
any, and the period's dates ("Pengeluaran 1 to 27 Desember 2026: …"), so a misreading shows.
"Left" always says what it is: income noted minus spending noted, not a bank balance.
Placeholders: {period}, {amounts}, {entries} ("1 entry", how_many.py), {count} (how many
asked), {category}, {currency}, {income}, {spending}, {amount}.
"""

from dataclasses import dataclass
from typing import Final

from ava.ask.how_many import ENTRY_FORMS, Forms


@dataclass(frozen=True)
class PlainLines:
    spending_total: str
    income_total: str
    category_spending: str
    category_income: str
    categories_spending: str  # a heading; one line per category follows
    categories_income: str
    biggest_one: str  # a heading; the entries table follows
    biggest_many: str
    biggest_one_income: str
    biggest_many_income: str
    examples: str  # before the biggest entries under a total
    in_each_currency: str  # ends a biggest heading over two currencies, after its colon goes
    left: str
    left_below_zero: str
    left_no_income: str
    nothing_spending: str
    nothing_income: str
    nothing_category: str
    nothing_at_all: str
    amounts_joined: str  # between rupiah and yen
    months: tuple[str, ...]
    entries: Forms  # "1 entry", "3 entries" (how_many.py)


LINES: Final[dict[str, PlainLines]] = {
    "id": PlainLines(
        entries=ENTRY_FORMS["id"],
        spending_total="Pengeluaran {period}: {amounts}, dari {entries}.",
        income_total="Pemasukan {period}: {amounts}, dari {entries}.",
        category_spending="Pengeluaran {category}, {period}: {amounts}, dari {entries}.",
        category_income="Pemasukan {category}, {period}: {amounts}, dari {entries}.",
        categories_spending="Pengeluaran per kategori, {period}:",
        categories_income="Pemasukan per kategori, {period}:",
        biggest_one="Pengeluaran terbesar, {period}:",
        biggest_many="{count} pengeluaran terbesar, {period}:",
        biggest_one_income="Pemasukan terbesar, {period}:",
        biggest_many_income="{count} pemasukan terbesar, {period}:",
        examples="Yang terbesar:",
        in_each_currency=", tiap mata uang sendiri:",
        left=(
            "Sisa {period}: {amount}. Ini pemasukan yang dicatat ({income}) dikurangi "
            "pengeluaran yang dicatat ({spending}), bukan saldo rekening."
        ),
        left_below_zero=(
            "Sisa {period}: kurang {amount}. Pengeluaran yang dicatat ({spending}) lebih "
            "besar dari pemasukan yang dicatat ({income}). Ini bukan saldo rekening."
        ),
        left_no_income=(
            "Belum ada pemasukan {currency} yang dicatat untuk {period}, jadi sisanya belum bisa "
            "dihitung. Pengeluaran {currency} yang dicatat: {spending}."
        ),
        nothing_spending="Belum ada pengeluaran yang dicatat untuk {period}.",
        nothing_income="Belum ada pemasukan yang dicatat untuk {period}.",
        nothing_category="Belum ada catatan {category} untuk {period}.",
        nothing_at_all="Belum ada catatan untuk {period}.",
        amounts_joined=" dan ",
        months=(
            "Januari",
            "Februari",
            "Maret",
            "April",
            "Mei",
            "Juni",
            "Juli",
            "Agustus",
            "September",
            "Oktober",
            "November",
            "Desember",
        ),
    ),
    "en": PlainLines(
        entries=ENTRY_FORMS["en"],
        spending_total="Spending, {period}: {amounts}, from {entries}.",
        income_total="Income, {period}: {amounts}, from {entries}.",
        category_spending="Spending on {category}, {period}: {amounts}, from {entries}.",
        category_income="Income from {category}, {period}: {amounts}, from {entries}.",
        categories_spending="Spending by category, {period}:",
        categories_income="Income by category, {period}:",
        biggest_one="Biggest expense, {period}:",
        biggest_many="{count} biggest expenses, {period}:",
        biggest_one_income="Biggest income, {period}:",
        biggest_many_income="{count} biggest incomes, {period}:",
        examples="The biggest:",
        in_each_currency=", in each currency:",
        left=(
            "Left, {period}: {amount}. That is income noted ({income}) minus spending noted "
            "({spending}), not a bank balance."
        ),
        left_below_zero=(
            "Left, {period}: short by {amount}. Spending noted ({spending}) is more than "
            "income noted ({income}). This is not a bank balance."
        ),
        left_no_income=(
            "No {currency} income is noted for {period}, so what is left can't be worked out. "
            "{currency} spending noted: {spending}."
        ),
        nothing_spending="No spending is noted for {period}.",
        nothing_income="No income is noted for {period}.",
        nothing_category="Nothing is noted under {category}, {period}.",
        nothing_at_all="Nothing is noted for {period}.",
        amounts_joined=" and ",
        months=(
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ),
    ),
    "ja": PlainLines(
        entries=ENTRY_FORMS["ja"],
        spending_total="{period}の支出：{amounts}（{entries}の記録から）。",
        income_total="{period}の収入：{amounts}（{entries}の記録から）。",
        category_spending="{period}の{category}の支出：{amounts}（{entries}の記録から）。",
        category_income="{period}の{category}の収入：{amounts}（{entries}の記録から）。",
        categories_spending="{period}のカテゴリ別の支出：",
        categories_income="{period}のカテゴリ別の収入：",
        biggest_one="{period}で一番大きい支出：",
        biggest_many="{period}の大きい支出{count}件：",
        biggest_one_income="{period}で一番大きい収入：",
        biggest_many_income="{period}の大きい収入{count}件：",
        examples="大きいもの：",
        in_each_currency="（通貨ごと）：",
        left=(
            "{period}の残り：{amount}。記録した収入（{income}）から記録した支出（{spending}）"
            "を引いた額で、口座の残高ではありません。"
        ),
        left_below_zero=(
            "{period}の残り：{amount}の不足。記録した支出（{spending}）が記録した収入"
            "（{income}）より多いです。口座の残高ではありません。"
        ),
        left_no_income=(
            "{period}は{currency}の収入の記録がないため、残りは計算できません。"
            "記録した{currency}の支出：{spending}。"
        ),
        nothing_spending="{period}の支出の記録はありません。",
        nothing_income="{period}の収入の記録はありません。",
        nothing_category="{period}の{category}の記録はありません。",
        nothing_at_all="{period}の記録はありません。",
        amounts_joined="、",
        months=tuple(f"{number}月" for number in range(1, 13)),
    ),
}
