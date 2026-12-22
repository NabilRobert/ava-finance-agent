"""Holdings for Ask's `holdings_worth` tool (slice A4, D54, D56): the person's worth on a
day, worked out by Yosan, in the shape the model quotes from.

The model never does the sums (phase 4, piece 5): each line already carries its value in
the home currency, and the owned, owed and net totals come with them. The tool answers
only for a person's own question with assets switched on (D51, AS16); otherwise it says
why, and returns no holdings. `note_holdings` reads what it returned, in-process or over
MCP alike: every figure for the numbers grader, every holding for the citation check, as
`find_my_entries` does for entries. The marks ("no price yet") and the gram come in the
question's language, in the sheet's words (sheet/render/words.py), as the model quotes
them as given.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Final, Literal, TypedDict

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetLanguage
from ava.holdings.asset_units import METALS, whole_units
from ava.holdings.worth import Line, Worth
from ava.holdings.worth_store import worth_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import HoldingSide, OwnerKind
from ava.parsing.amount import Currency
from ava.request.fields import FIRST_DAY, LAST_DAY
from ava.request.owners import home_currency_of, owner_today
from ava.sheet.render.holding_rows import notes
from ava.sheet.render.words import WORDS, SheetWords

OK: Final = "ok"
PERSONAL_ONLY: Final = "personal_only"  # holdings are a person's own; no business has any (D51)
ASSETS_OFF: Final = "assets_off"
PRICE_SIGNIFICANT_DIGITS = 4  # "0.009401": enough for a rate's first digits to be right
DAY_OUT_OF_RANGE: Final = "day_out_of_range"  # the model picks the day: past 2100 is refused


class HoldingLine(TypedDict):
    """One holding as the model quotes it, its value already in the home currency."""

    holding_id: str
    name: str
    kind: str  # the person's own kind's name (D61), else the built-in kind
    side: str  # owned or owed
    own_amount: str  # "10.5 gram", "USD 500.00"
    value: int | None  # whole home-currency units; None with no price yet
    price_per_unit: int | str | None  # a price below 1 as a decimal string; None: no price
    price_time: str | None  # when the price was fetched, to the minute
    marks: list[str]  # "estimate", "no price yet" and the like, in the question's language


class HoldingsWorth(TypedDict):
    """holdings_worth's answer: the lines and Yosan's own totals, which the model quotes."""

    status: Literal["ok"]
    day: str
    home_currency: str
    owned: int
    owed: int
    net_worth: int
    holdings_without_a_price: int
    biggest_owned_holding_id: str | None  # None when nothing owned has a value
    lines: list[HoldingLine]


class NoHoldings(TypedDict):
    """Why holdings_worth has no holdings to show."""

    status: Literal["personal_only", "assets_off", "day_out_of_range"]


type HoldingsResult = HoldingsWorth | NoHoldings


@dataclass
class HoldingsSeen:
    """What the tool returned to one answer: the holdings it may cite, and its figures."""

    holding_ids: set[uuid.UUID] = field(default_factory=set[uuid.UUID])
    figures: set[int] = field(default_factory=set[int])
    # The lines themselves, for the AI judge only (src/ava/ask/judge.py); never stored.
    lines: list[dict[str, object]] = field(default_factory=list[dict[str, object]])


def words_for(language: str) -> SheetWords:
    """The sheet's words in the question's language; English for one Yosan doesn't know."""
    try:
        return WORDS[SheetLanguage(language)]
    except ValueError:
        return WORDS[SheetLanguage.EN]


def own_amount(line: Line, words: SheetWords) -> str:
    """The holding's own amount as a person reads it: "10.5 gram", "USD 500.00"."""
    unit = line.holding.unit
    amount = whole_units(line.amount_minor, unit)
    return f"{amount:f} {words.gram}" if unit in METALS else f"{unit} {amount:f}"


def _price_for_model(price: Decimal) -> int | str:
    """A price of 1 or more as a whole number, as values are. One below 1, such as a rupiah
    in yen (about 0.0094), as a decimal string with its first digits: rounded whole it was
    ¥0, which the model quoted and the numbers grader accepted."""
    if price >= 1 or price <= 0:
        return int(price.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    step = Decimal(1).scaleb(price.adjusted() - PRICE_SIGNIFICANT_DIGITS + 1)
    return f"{price.quantize(step, rounding=ROUND_HALF_UP):f}"


def line_for_model(line: Line, day: date, words: SheetWords) -> HoldingLine:
    """One line as the model quotes it. A holding of the person's own kind (D61) is named by
    that kind, so "berapa total saham saya" finds their Saham, not "other"."""
    holding = line.holding
    price = line.price
    return {
        "holding_id": str(holding.holding_id),
        "name": holding.name,
        "kind": holding.custom_kind_name or str(holding.kind),
        "side": str(holding.side),
        "own_amount": own_amount(line, words),
        "value": line.value,
        "price_per_unit": None if price is None else _price_for_model(price.price),
        "price_time": None if price is None else price.fetched_at.isoformat(timespec="minutes"),
        "marks": notes(line, day, words),
    }


def biggest_owned(worth: Worth) -> str | None:
    """The owned holding worth the most, estimates included. Worked out here, as the model
    left an estimated house out when ranking and named smaller priced stocks instead."""
    valued = [line for line in worth.lines if line.holding.side == HoldingSide.OWNED and line.value]
    if not valued:
        return None
    biggest = max(valued, key=lambda line: line.value or 0)
    return str(biggest.holding.holding_id)


def worth_for_model(worth: Worth, words: SheetWords) -> HoldingsWorth:
    return {
        "status": OK,
        "day": worth.day.isoformat(),
        "home_currency": worth.home,
        "owned": worth.owned,
        "owed": worth.owed,
        "net_worth": worth.net,
        "holdings_without_a_price": worth.excluded,
        "biggest_owned_holding_id": biggest_owned(worth),
        "lines": [line_for_model(line, worth.day, words) for line in worth.lines],
    }


async def holdings_for_model(
    connection: AsyncConnection, owner: Owner, day: date | None, language: str = "en"
) -> HoldingsResult:
    """The worth on `day` (the person's today if None), or why there is none; the
    connection is scoped to the owner."""
    if owner.kind != OwnerKind.USER:
        return {"status": PERSONAL_ONLY}
    home = await home_currency_of(connection, owner.owner_id) or Currency.IDR
    wanted = day or await owner_today(connection, owner.owner_id)
    if not FIRST_DAY <= wanted <= LAST_DAY:
        return {"status": DAY_OUT_OF_RANGE}
    worth = await worth_for(connection, owner.owner_id, str(home), wanted)
    if worth is None:
        return {"status": ASSETS_OFF}
    return worth_for_model(worth, words_for(language))


def note_holdings(seen: HoldingsSeen, result: HoldingsResult) -> None:
    """Keeps what one holdings_worth call returned: its holdings and every figure in it.
    A price below 1 is a decimal string, which no whole-number figure can match: left out."""
    if result["status"] != OK:
        return
    for line in result["lines"]:
        seen.holding_ids.add(uuid.UUID(line["holding_id"]))
        seen.figures.update(
            figure for figure in (line["value"], line["price_per_unit"]) if isinstance(figure, int)
        )
        seen.lines.append(dict(line))
    totals: dict[str, object] = {
        "day": result["day"],
        "owned": result["owned"],
        "owed": result["owed"],
        "net_worth": result["net_worth"],
        "holdings_without_a_price": result["holdings_without_a_price"],
    }
    seen.figures.update({result["owned"], result["owed"], abs(result["net_worth"])})
    # The judge checks a quoted total against these, not against a sum of the lines.
    seen.lines.append(totals)
