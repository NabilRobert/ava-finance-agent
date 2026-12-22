"""The holdings tool names the biggest owned holding, worked out by Yosan: the model kept
answering "which holding is worth the most?" with a priced one and skipped a bigger
estimated house (src/ava/ask/holdings.py: worth_for_model)."""

import uuid
from datetime import date

from ava.ask.holdings import words_for, worth_for_model
from ava.holdings.worth import Holding, Line, Worth
from ava.metadata.vocabulary import HoldingKind, HoldingSide

TODAY = date(2026, 12, 16)
HOUSE_ID, STOCKS_ID, LOAN_ID, GOLD_ID = (uuid.uuid4() for _ in range(4))


def _line(holding_id: uuid.UUID, side: HoldingSide, value: int | None, is_estimate: bool) -> Line:
    holding = Holding(
        holding_id=holding_id,
        side=side,
        kind=HoldingKind.OTHER,
        name=str(holding_id)[:8],
        unit="IDR",
        added_on=TODAY,
        closed_on=None,
        yearly_rate_bps=600 if is_estimate else None,
        amounts=[(TODAY, value or 1)],
    )
    return Line(holding, value or 1, None, value, is_estimate, False, TODAY)


def _worth(lines: list[Line]) -> Worth:
    owned = sum(line.value or 0 for line in lines if line.holding.side == HoldingSide.OWNED)
    owed = sum(line.value or 0 for line in lines if line.holding.side == HoldingSide.OWED)
    return Worth(TODAY, "IDR", lines, owned, owed, excluded=0, liquid=0)  # not read here


def test_an_estimated_house_worth_more_than_priced_stocks_is_the_biggest_holding() -> None:
    worth = _worth(
        [
            _line(STOCKS_ID, HoldingSide.OWNED, 85_322_000, is_estimate=False),
            _line(LOAN_ID, HoldingSide.OWED, 400_000_000, is_estimate=False),
            _line(GOLD_ID, HoldingSide.OWNED, None, is_estimate=False),
            _line(HOUSE_ID, HoldingSide.OWNED, 321_458_821, is_estimate=True),
        ]
    )

    result = worth_for_model(worth, words_for("en"))

    assert result["biggest_owned_holding_id"] == str(HOUSE_ID)


def test_nothing_owned_with_a_value_names_no_biggest_holding() -> None:
    worth = _worth([_line(GOLD_ID, HoldingSide.OWNED, None, is_estimate=False)])

    assert worth_for_model(worth, words_for("en"))["biggest_owned_holding_id"] is None
