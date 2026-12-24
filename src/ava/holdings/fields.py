"""The fields the web sends to add or change a holding (slice A3), defined once.

The web back end takes these from the browser as they are (`src/web/routes/assets.py`) and
Yosan's API takes the same ones (`src/ava/api/holding_edits.py`), so a limit changes in one
place and the web refuses a bad value as Yosan would. The person comes from the path, never
from the body. Units, purchase currencies and the kind a unit fits are checked by Yosan
(`holding_edits.check_fits`), since they need the person's home currency. A custom kind
(D61, `custom_kind_id`) makes the kind `other`; whose it is and its side are checked by
Yosan too (src/ava/holdings/kind_choice.py).
"""

import uuid
from typing import Annotated

from pydantic import BaseModel, Field

from ava.content.asset_tables import MAX_YEARLY_RATE_BPS
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.request.fields import (
    BIGINT_MAX,
    BoundedDay,
    CategoryName,
    HoldingDescription,
    HoldingName,
    NoticeVersion,
)

# Minor units of the holding's unit (src/ava/holdings/asset_units.py); past bigint Postgres
# refuses it.
AmountMinor = Annotated[int, Field(ge=0, le=BIGINT_MAX)]
YearlyRate = Annotated[int, Field(ge=-MAX_YEARLY_RATE_BPS, le=MAX_YEARLY_RATE_BPS)]


class AssetsChoiceFields(BaseModel):
    """Switching assets on (under the notice shown) or off; Yosan adds where it was chosen."""

    is_on: bool
    notice_version: NoticeVersion


class NewHoldingFields(BaseModel):
    """The Add form: a holding and its first amount. `on_day` is the person's today: left
    out, Yosan fills it in; an earlier day is refused (no back-dating, AS13)."""

    side: HoldingSide
    kind: HoldingKind
    name: HoldingName
    description: HoldingDescription | None = None
    unit: str
    amount_minor: AmountMinor
    on_day: BoundedDay | None = None
    purchase_price_minor: AmountMinor | None = None
    purchase_currency: str | None = None
    purchase_on: BoundedDay | None = None
    yearly_rate_bps: YearlyRate | None = None
    custom_kind_id: uuid.UUID | None = None  # one of the person's own kinds (D61)


class HoldingChangeFields(BaseModel):
    """The drawer's changes. A field left out stays; an optional one sent as null is cleared.
    Side and unit never change: a different one is a different holding. A fixed kind sent
    without `custom_kind_id` clears the custom one."""

    name: HoldingName | None = None
    description: HoldingDescription | None = None
    kind: HoldingKind | None = None
    custom_kind_id: uuid.UUID | None = None
    purchase_price_minor: AmountMinor | None = None
    purchase_currency: str | None = None
    purchase_on: BoundedDay | None = None
    yearly_rate_bps: YearlyRate | None = None
    # Liquid or not for this holding alone (D103); null follows its kind again.
    is_liquid: bool | None = None


class KindLiquidityFields(BaseModel):
    """Whether an owned fixed kind counts as liquid for the person (D103)."""

    is_liquid: bool


class NewAmountFields(BaseModel):
    """A new dated row, the drawer's "Jumlah baru" (AS6). `on_day` defaults to today."""

    on_day: BoundedDay | None = None
    amount_minor: AmountMinor


class AmountFixFields(BaseModel):
    """Fixing a mistyped row; a field left out stays."""

    on_day: BoundedDay | None = None
    amount_minor: AmountMinor | None = None


class CloseFields(BaseModel):
    """Sold or paid off (AS8): it leaves the total after this day and stays in the history."""

    closed_on: BoundedDay


# A custom kind's name has a custom category's limits (D61, D60): 40 characters, trimmed.
KindName = CategoryName
# Where a deleted kind's holdings go: a fixed kind's value or a kind id, at most a uuid's text.
MAX_MOVE_TO_CHARS = 36


class NewKindFields(BaseModel):
    """Account's "+ Jenis baru", or the bot's. Left out, Yosan picks the look: the next
    colour in turn and the tag icon."""

    name: KindName
    side: HoldingSide
    colour: str | None = Field(default=None, max_length=20)
    icon: str | None = Field(default=None, max_length=30)
    is_liquid: bool | None = None  # None: the name decides (D108); an owed kind never is (D95)


class KindChangeFields(BaseModel):
    """A new name, colour, icon or liquid answer; a field left out stays. The side never
    changes."""

    name: KindName | None = None
    colour: str | None = Field(default=None, max_length=20)
    icon: str | None = Field(default=None, max_length=30)
    is_liquid: bool | None = None  # None: stays as it is
