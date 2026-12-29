"""Reads a holdings question code can answer itself (D155): every word known, or nothing.

The reader is D125's (ask/plain_tokens.py: tokens_of) with a lexicon of its own, from
ask/holdings_words.py. It is stricter than the router (ask/router.py), which only looks for
a holding word: anything it doesn't know, a day, a second holding, a price, a "why", sends
the question on, and the router's path (the holdings rows or the agent) answers as today.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from ava.ask import holdings_words as words
from ava.ask.plain_tokens import Lexicon, Role, Token, tokens_of
from ava.ask.router import HoldingWord
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.holding_words import CURRENCY_WORDS, YEN_WORDS

type HoldingsShape = Literal["value", "list", "owned", "owed", "net_worth", "biggest"]


@dataclass(frozen=True)
class HoldingsAsked:
    shape: HoldingsShape
    holding: HoldingWord | None = None  # the holding a "value" question names; else None


HOLDING_KIND_OF: Final = words.holding_words()


def _lexicon() -> Lexicon:
    lexicon: Lexicon = {}
    tables: tuple[tuple[Role, tuple[str, ...]], ...] = (
        ("how_much", words.HOW_MUCH),
        ("holdings_word", words.HOLDINGS_WORDS),
        ("list", words.LIST_WORDS),
        ("total", words.TOTAL_WORDS),
        ("owed", words.OWED_WORDS),
        ("net_worth", words.NET_WORTH_WORDS),
        ("biggest", words.BIGGEST_WORDS),
        ("filler", words.FILLERS),
    )
    for role, phrases in tables:
        lexicon.update({phrase: Token(role) for phrase in phrases})
    lexicon.update({word: Token("holding", word) for word in HOLDING_KIND_OF})
    return lexicon


HOLDINGS_LEXICON: Final = _lexicon()

# The roles each shape may have beside its own; any other sends the question on.
_ALLOWED: Final[dict[HoldingsShape, frozenset[Role]]] = {
    "net_worth": frozenset({"net_worth", "how_much", "total"}),
    "biggest": frozenset({"biggest", "holdings_word", "how_much"}),
    "owed": frozenset({"owed", "how_much", "total"}),
    "owned": frozenset({"holdings_word", "total", "how_much"}),
    "list": frozenset({"holdings_word", "list", "how_much"}),
    "value": frozenset({"holding", "how_much", "total"}),
}


def read_holdings(question: str) -> HoldingsAsked | None:
    """The holdings question asked; None when any word is unknown or the shape unclear."""
    tokens = tokens_of(question, HOLDINGS_LEXICON)
    if not tokens:
        return None
    roles: Counter[Role] = Counter(token.role for token in tokens)
    shape = _shape_of(roles)
    if shape is None or not set(roles) <= _ALLOWED[shape]:
        return None
    if shape != "value":
        return HoldingsAsked(shape)
    [holding] = [token for token in tokens if token.role == "holding"]
    word = str(holding.value)
    return HoldingsAsked(shape, HoldingWord(word, HOLDING_KIND_OF[word]))


def _shape_of(roles: Counter[Role]) -> HoldingsShape | None:
    """The one shape the words name; the allowed roles are checked after."""
    for shape in ("net_worth", "biggest", "owed"):
        if roles[shape]:
            return shape
    if roles["holdings_word"]:
        return "owned" if roles["total"] else "list"
    if roles["holding"] == 1:
        return "value"
    return None


def _currency_of(word: str) -> str | None:
    """The one currency a word names ("dolar" is USD, "yen" JPY); None for a word of any
    foreign money ("valas")."""
    if word in YEN_WORDS:
        return "JPY"
    for currency, currency_words in CURRENCY_WORDS.items():
        if word in currency_words:
            return currency
    return None


def _is_of_kind(holding: HoldingWord, line: Mapping[str, object]) -> bool:
    """Whether the line is of the kind the word names. A currency word is one currency:
    "my dollars" is no yen (bug 209). A foreign currency line's own amount starts with its
    currency ("USD 500.00", holdings.py: own_amount)."""
    if holding.kind is None or str(line["kind"]).casefold() != holding.kind.value:
        return False
    currency = _currency_of(holding.word.casefold())
    if holding.kind != HoldingKind.FOREIGN_CURRENCY or currency is None:
        return True
    return str(line["own_amount"]).split(" ", 1)[0] == currency


def held_lines[Line: Mapping[str, object]](
    holding: HoldingWord, lines: Sequence[Line]
) -> list[Line]:
    """The person's own holdings the question names: by kind, by the person's own kind's
    name (D61), or by a word of the holding's name. "stocks" finds no "Saham": none, and
    the question goes to the model, which can tell. Only what is owned: a debt named
    "Pinjaman emas" is no gold (bug 208)."""
    word = holding.word.casefold()
    found: list[Line] = []
    for line in lines:
        if line["side"] != HoldingSide.OWNED:
            continue
        kind = str(line["kind"]).casefold()
        if (
            _is_of_kind(holding, line)
            or kind == word
            or word in str(line["name"]).casefold().split()
        ):
            found.append(line)
    return found
