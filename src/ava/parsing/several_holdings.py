"""A holding and more in one message: "tabungan bca 5jt, dana darurat 10jt" (parsing/holdings.py
reads one, so the second amount was lost without a word), or "tabungan bca 5jt, kopi 25rb".

A card holds one holding, so the first is drafted and the chats say which others to send on
their own (holdings/drafts.py: _read). Split only when the first part is a holding with its
amount and every other is one too, or an entry: "tabungan budi dan ani 5jt" is one message,
and "tabungan bca 5jt, buat nikah" too.
"""

from typing import Final

from ava.parsing.amount import clean_text
from ava.parsing.holding_place import BETWEEN_PARTS
from ava.parsing.holding_words import ALWAYS_A_HOLDING, BANKS
from ava.parsing.holdings import HoldingRead, OwnKinds, read_holding
from ava.parsing.instalments import pays_an_instalment
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY, OTHER_INCOME_CATEGORY
from ava.parsing.message import read_message

# What savings at a bank are called before its name: "tabungan bca", "deposito mandiri".
SAVINGS_LEADS: Final = frozenset({"tabungan", "deposito", "saldo", "rekening", "savings"})
# "emas 10 gram, dari gaji 5jt": what follows tells of the holding, so it is no entry.
TELLS_OF_THE_HOLDING: Final = frozenset({"dari", "buat", "untuk", "from", "for"})


def separate_holdings(text: str, home: str, own_kinds: OwnKinds) -> list[str]:
    """The message of each holding and entry in `text`, the drafted holding first, or `text`
    alone when it is about one holding."""
    first, *others = [part.strip() for part in BETWEEN_PARTS.split(text) if part.strip()] or [text]
    if others and pays_an_instalment(clean_text(first)):  # a payment is no holding to draft
        first, others = others[0], [first, *others[1:]]
    lead = first.split()[0].rstrip(":") if first else ""
    if not others or not _is_whole(first, home, own_kinds):
        return [text]
    parts = [first]
    for part in others:
        as_holding = _led_by(lead, part)
        if _is_whole(as_holding, home, own_kinds):
            parts.append(as_holding)
        elif _is_an_entry(part):
            parts.append(part)
        else:
            return [text]
    return parts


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


def _is_an_entry(part: str) -> bool:
    """Whether `part` pays an instalment, or is money spent or earned on something Yosan knows a
    category for ("kopi 25rb", "gaji 10jt"). Without one it may be the holding's own: "beli 14jt", "bunga 50rb"."""
    if pays_an_instalment(clean_text(part)):
        return True
    read = read_message(part)
    if read is None or part.split()[0].lower() in TELLS_OF_THE_HOLDING:
        return False
    return read.category not in (DEFAULT_SPENDING_CATEGORY, OTHER_INCOME_CATEGORY)
