"""The sentences of the holdings answers code writes (D155), in Indonesian and English.

As D125's plain answers do (ask/plain_lines.py), each starts by saying what was read and
for which day ("Kekayaan bersih per 29 Desember 2026: …"), so a misreading shows. Each total
says what it is made of and what it leaves out: what is owed, or a holding with no price
yet. Placeholders: {day}, {amount}, {owned}, {owed}, {count}, {word}.
"""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class HoldingsLines:
    value: str  # a heading; one line per holding follows
    value_total: str  # under two or more holdings
    listed: str  # a heading
    list_totals: str
    nothing_held: str
    owned: str
    owned_alone: str  # with nothing owed
    owed: str
    nothing_owed: str
    net_worth: str
    net_worth_below_zero: str
    biggest: str
    nothing_valued: str
    left_out: str  # holdings with no price yet, which no total counts
    price_on: str  # after a holding priced from the market
    owed_mark: str  # after a holding that is owed, in a list of both


LINES: Final[dict[str, HoldingsLines]] = {
    "id": HoldingsLines(
        value="{word} kamu per {day}:",
        value_total="Jumlahnya: {amount}.",
        listed="Aset dan utang kamu per {day}:",
        list_totals="Total aset {owned}, total utang {owed}.",
        nothing_held="Belum ada aset atau utang yang dicatat per {day}.",
        owned="Total aset per {day}: {amount}, belum dikurangi utang ({owed}).",
        owned_alone="Total aset per {day}: {amount}. Tidak ada utang yang dicatat.",
        owed="Total utang per {day}: {amount}.",
        nothing_owed="Belum ada utang yang dicatat per {day}.",
        net_worth=(
            "Kekayaan bersih per {day}: {amount}. Ini aset ({owned}) dikurangi utang ({owed})."
        ),
        net_worth_below_zero=(
            "Kekayaan bersih per {day}: kurang {amount}. Utang ({owed}) lebih besar dari aset "
            "({owned})."
        ),
        biggest="Aset dengan nilai terbesar per {day}:",
        nothing_valued="Belum ada aset yang sudah ada nilainya per {day}.",
        left_out="Belum dihitung karena belum ada harganya: {count}.",
        price_on="harga {day}",
        owed_mark="utang",
    ),
    "en": HoldingsLines(
        value="Your {word}, as of {day}:",
        value_total="Together: {amount}.",
        listed="What you own and owe, as of {day}:",
        list_totals="Owned in all {owned}, owed in all {owed}.",
        nothing_held="Nothing owned or owed is noted as of {day}.",
        owned="Everything you own, as of {day}: {amount}, before what you owe ({owed}).",
        owned_alone="Everything you own, as of {day}: {amount}. Nothing owed is noted.",
        owed="Everything you owe, as of {day}: {amount}.",
        nothing_owed="Nothing owed is noted as of {day}.",
        net_worth=(
            "Net worth, as of {day}: {amount}. That is what you own ({owned}) minus what you "
            "owe ({owed})."
        ),
        net_worth_below_zero=(
            "Net worth, as of {day}: short by {amount}. What you owe ({owed}) is more than "
            "what you own ({owned})."
        ),
        biggest="The holding worth the most, as of {day}:",
        nothing_valued="None of your holdings has a value yet, as of {day}.",
        left_out="Not counted, with no price yet: {count}.",
        price_on="price of {day}",
        owed_mark="owed",
    ),
}
