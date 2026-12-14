"""The fields the web sends to add or change a holding (slice A3), defined once.

The web back end takes these from the browser as they are (`src/web/routes_assets.py`) and
Yosan's API takes the same ones (`src/ava/api_holding_edits.py`), so a limit changes in one
place and the web refuses a bad value as Yosan would. The person comes from the path, never
from the body. Units, purchase currencies and the kind a unit fits are checked by Yosan
(`holding_edits.check_fits`), since they need the person's home currency.
"""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field

from ava.content.asset_tables import MAX_YEARLY_RATE_BPS
from ava.fields import BIGINT_MAX, HoldingName
from ava.metadata.vocabulary import HoldingKind, HoldingSide

# Minor units of the holding's unit (src/ava/asset_units.py); past bigint Postgres refuses it.
AmountMinor = Annotated[int, Field(ge=0, le=BIGINT_MAX)]
YearlyRate = Annotated[int, Field(ge=-MAX_YEARLY_RATE_BPS, le=MAX_YEARLY_RATE_BPS)]


class AssetsChoiceFields(BaseModel):
    """Switching assets on (under the notice shown) or off; Yosan adds where it was chosen."""

    is_on: bool
    notice_version: int = Field(gt=0)


class NewHoldingFields(BaseModel):
    """The Add form: a holding and its first amount. `on_day` is the person's today: left
    out, Yosan fills it in; an earlier day is refused (no back-dating, AS13)."""

    side: HoldingSide
    kind: HoldingKind
    name: HoldingName
    unit: str
    amount_minor: AmountMinor
    on_day: date | None = None
    purchase_price_minor: AmountMinor | None = None
    purchase_currency: str | None = None
    purchase_on: date | None = None
    yearly_rate_bps: YearlyRate | None = None


class HoldingChangeFields(BaseModel):
    """The drawer's changes. A field left out stays; an optional one sent as null is cleared.
    Side and unit never change: a different one is a different holding."""

    name: HoldingName | None = None
    kind: HoldingKind | None = None
    purchase_price_minor: AmountMinor | None = None
    purchase_currency: str | None = None
    purchase_on: date | None = None
    yearly_rate_bps: YearlyRate | None = None


class NewAmountFields(BaseModel):
    """A new dated row, the drawer's "Jumlah baru" (AS6). `on_day` defaults to today."""

    on_day: date | None = None
    amount_minor: AmountMinor


class AmountFixFields(BaseModel):
    """Fixing a mistyped row; a field left out stays."""

    on_day: date | None = None
    amount_minor: AmountMinor | None = None


class CloseFields(BaseModel):
    """Sold or paid off (AS8): it leaves the total after this day and stays in the history."""

    closed_on: date
