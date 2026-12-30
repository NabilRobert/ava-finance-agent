"""Several holdings in one message: "tabungan bca 5jt, dana darurat 10jt" (parsing/holdings.py
reads one, so the second amount was lost without a word).

A card holds one holding, so the first is drafted and the chats say which others to send on
their own (holdings/drafts.py: _read). Split only when every part is a holding with its
amount: "tabungan budi dan ani 5jt" is one, and "tabungan bca 5jt, buat nikah" too.
"""

import re
from typing import Final

from ava.parsing.holding_place import CLAUSE_MARK
from ava.parsing.holding_words import ALWAYS_A_HOLDING, BANKS
from ava.parsing.holdings import HoldingRead, OwnKinds, read_holding

# What savings at a bank are called before its name: "tabungan bca", "deposito mandiri".
SAVINGS_LEADS: Final = frozenset({"tabungan", "deposito", "saldo", "rekening", "savings"})
_BETWEEN: Final = re.compile(rf"{CLAUSE_MARK.pattern}|\s(?:dan|sama|and|&|\+)\s", re.IGNORECASE)


def separate_holdings(text: str, home: str, own_kinds: OwnKinds) -> list[str]:
    """The message of each holding in `text`, or `text` alone when it is about one."""
    first, *others = [part.strip() for part in _BETWEEN.split(text) if part.strip()] or [text]
    lead = first.split()[0].rstrip(":") if first else ""
    parts = [first, *(_led_by(lead, part) for part in others)]
    if others and all(_is_whole(part, home, own_kinds) for part in parts):
        return parts
    return [text]


def _led_by(lead: str, part: str) -> str:
    """`part` as it can be sent on its own: the first one's word is meant for it too in "aset
    mobil 90jt, motor 15jt" and "tabungan bca 5jt, mandiri 3jt"."""
    said, starts = lead.lower(), part.split()[0].lower()
    if said in ALWAYS_A_HOLDING and starts not in ALWAYS_A_HOLDING:
        return f"{lead} {part}"
    if said in SAVINGS_LEADS and starts in BANKS:
        return f"{lead} {part}"
    return part


def _is_whole(part: str, home: str, own_kinds: OwnKinds) -> bool:
    read = read_holding(part, home, own_kinds)
    return isinstance(read, HoldingRead) and read.amount_minor is not None
