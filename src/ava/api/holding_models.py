"""The JSON answers of the holding routes, one Pydantic model each.

Each is its route's `response_model`, so FastAPI documents it; a route that answers with a
JSONResponse (a status other than 200, or a refusal beside it) builds its body with
`model_dump(mode="json")`. src/ava_client/holding_types.py mirrors each as a TypedDict of the
same name for the bot. A recorded request's answer is kept as it was sent (src/ava/
recorded.py), so the drafts, ✅ and the web's saves (src/ava/holdings/) build theirs from
here too. The assets switch's and the deletion's answers sit with their routes
(api/assets.py, api/holding_deletion.py).

Amounts (`amount_minor`, `value`, the totals) are whole numbers: minor units of the
holding's own unit for its amount (src/ava/holdings/asset_units.py), whole home-currency
units for a value. Times stay text as `isoformat()` writes them (`+00:00`): Pydantic would
rewrite a datetime's offset as `Z`.
"""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel

from ava.holdings.custom_holding_kinds import CountedKind, CustomKind
from ava.holdings.worth import Line, Worth, is_liquid
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.request.json_types import JsonObject

# A recorded request's answer (src/ava/request/recorded.py), as the routes pass it on: the work's
# answer dumped as JSON with its request_id, a refusal, or a repeat's first answer.
type RecordedAnswer = JsonObject


class CustomKindLookResponse(BaseModel):
    """One of the person's own kinds as the worth's breakdown draws it."""

    kind_id: str
    name: str
    side: HoldingSide
    colour: str
    icon: str
    is_liquid: bool  # counted as liquid on the Assets page (D95); false for an owed kind

    @classmethod
    def of(cls, kind: CustomKind) -> Self:
        return cls(
            kind_id=str(kind.kind_id),
            name=kind.name,
            side=kind.side,
            colour=kind.colour,
            icon=kind.icon,
            is_liquid=kind.is_liquid,
        )


class CustomKindResponse(CustomKindLookResponse):
    """One of the person's own kinds as Account's list shows it."""

    holding_count: int  # holdings of it, open or closed: deleting asks where they go

    @classmethod
    def counted(cls, kind: CustomKind, holding_count: int = 0) -> Self:
        return cls(**CustomKindLookResponse.of(kind).model_dump(), holding_count=holding_count)

    @classmethod
    def of_counted(cls, counted: CountedKind) -> Self:
        return cls.counted(counted.kind, counted.holding_count)


class HoldingKindsResponse(BaseModel):
    """GET /v1/people/{id}/holdings/kinds: every kind a holding may take, and the looks a new
    one of the person's may take."""

    fixed: dict[HoldingSide, list[HoldingKind]]  # the fixed kinds of each side
    fixed_liquid: dict[HoldingKind, bool]  # each owned fixed kind: liquid for them (D103)
    custom: list[CustomKindResponse]  # the person's own, A to Z
    # A new own kind with one of these names starts liquid (D108), as tidy_name leaves it,
    # case-folded: the web's switch shows it before the person saves.
    liquid_names: list[str]
    colours: list[str]
    icons: list[str]
    max_custom: int  # how many of their own a person may have


class FixedKindLiquidityResponse(BaseModel):
    """An owned fixed kind's liquid answer, just chosen (D103)."""

    kind: HoldingKind
    is_liquid: bool


class KindResponse(BaseModel):
    """A kind just added or changed."""

    kind: CustomKindResponse


class KindsMovedResponse(BaseModel):
    """A kind deleted: how many holdings moved to the kind they named."""

    moved: int


class WorthLineResponse(BaseModel):
    """One holding's line in the worth, as /aset and the Assets page draw it."""

    holding_id: str
    side: HoldingSide
    kind: HoldingKind  # `other` for one of the person's own kinds
    name: str
    unit: str
    amount_minor: int  # the holding's own amount that day
    amount_on: date  # the day of the amount used: typed then, or grown from then
    value: int | None  # in whole home-currency units; None with no price yet
    price: str | None  # per whole unit, a decimal as text; None when none was needed or found
    price_at: str | None  # when the price was fetched (ISO time); None with no price
    price_source: str | None  # None with no price
    is_estimate: bool  # grown by the person's own yearly rate
    yearly_rate_bps: int | None  # None: no rate set
    is_stale: bool
    custom_kind_id: str | None  # None: a fixed kind
    is_liquid: bool  # counted as liquid (D95); false for what is owed

    @classmethod
    def of(cls, line: Line) -> Self:
        holding = line.holding
        price = line.price
        return cls(
            holding_id=str(holding.holding_id),
            side=holding.side,
            kind=holding.kind,
            name=holding.name,
            unit=holding.unit,
            amount_minor=line.amount_minor,
            amount_on=line.amount_on,
            value=line.value,
            price=None if price is None else str(price.price),
            price_at=None if price is None else price.fetched_at.isoformat(),
            price_source=None if price is None else price.source,
            is_estimate=line.is_estimate,
            yearly_rate_bps=holding.yearly_rate_bps,
            is_stale=line.is_stale,
            custom_kind_id=None if holding.custom_kind_id is None else str(holding.custom_kind_id),
            is_liquid=is_liquid(holding),
        )


class WorthResponse(BaseModel):
    """GET /v1/people/{id}/worth: the total and its lines, with every one of the person's own
    kinds (D61), so one call draws the breakdown by kind."""

    day: date
    home_currency: str
    owned: int
    owed: int
    net: int
    excluded: int  # holdings left out for want of a price
    liquid: int  # of `owned`, what can be spent now or sold within days (D95)
    not_liquid: int  # the rest of `owned`
    lines: list[WorthLineResponse]
    custom_kinds: list[CustomKindLookResponse]
    price_credit: str  # whose prices these are: its link must show with them (D53)


class WorthPointResponse(BaseModel):
    """One point on the Assets page's line: the totals on a day, no lines."""

    day: date
    owned: int
    owed: int
    net: int
    excluded: int

    @classmethod
    def of(cls, worth: Worth) -> Self:
        return cls(
            day=worth.day,
            owned=worth.owned,
            owed=worth.owed,
            net=worth.net,
            excluded=worth.excluded,
        )


class WorthHistoryResponse(BaseModel):
    """GET /v1/people/{id}/worth/history: the totals at each month end, plus today (AS13)."""

    home_currency: str
    points: list[WorthPointResponse]


class HoldingAmountResponse(BaseModel):
    """One dated amount in the drawer's history."""

    amount_id: str
    on_day: date
    amount_minor: int
    edited_at: str | None  # when a mistyped amount was fixed (ISO time); None if never


class HoldingDetailResponse(BaseModel):
    """One holding as the web's drawer shows it: its details, its amounts newest first, and
    today's line."""

    holding_id: str
    side: HoldingSide
    kind: HoldingKind
    custom_kind_id: str | None  # None: a fixed kind
    name: str
    description: str | None
    unit: str
    added_on: date
    changed_on: date  # where the person is, the day its newest amount was written or fixed
    closed_on: date | None  # None while it is open
    yearly_rate_bps: int | None
    purchase_price_minor: int | None
    purchase_currency: str | None
    purchase_on: date | None
    is_liquid_chosen: bool | None  # its own liquid answer (D103); None: it follows its kind
    amounts: list[HoldingAmountResponse]
    line: WorthLineResponse | None  # None once it is closed


class SavedHoldingResponse(HoldingDetailResponse):
    """A holding or amount just added: the holding's detail and the request that saved it."""

    request_id: str


class StatusResponse(BaseModel):
    """A change with nothing more to say than that it happened."""

    status: Literal["discarded", "reminded"]


class HoldingDraftResponse(BaseModel):
    """A holding draft's card: the draft with the person's changes, and what it still needs."""

    status: Literal["draft"]
    draft_id: str
    holding_id: str | None  # the holding an update is for; None for a new one
    side: HoldingSide
    kind: HoldingKind | None  # None until the person picks it
    custom_kind_id: str | None  # one of the person's own kinds (D61); None for a fixed kind
    custom_kind_name: str | None
    name: str
    description: str | None
    unit: str
    amount_minor: int | None  # None until typed, or after a kind's unit replaced the unit
    previous_amount_minor: int | None  # an update's amount before it; None for a new one
    on_day: date
    needs: list[Literal["kind", "amount_minor"]]


class HoldingChoiceResponse(BaseModel):
    """One of several open holdings a message's name matched: the person picks which."""

    holding_id: str
    name: str


class HoldingDraftReadResponse(HoldingDraftResponse):
    """POST /v1/holdings/drafts: the draft, the holdings to pick from when several
    match, and what else the message named."""

    which_holding: list[HoldingChoiceResponse]  # empty unless several holdings match
    # The message's other holdings, each to be sent on its own: a draft holds one.
    left_out: list[str] = []


class DraftNotReadResponse(BaseModel):
    """POST /v1/holdings/drafts with no draft: a card or account number (nothing is kept),
    no holding in the message, or a message that may be spending or a holding."""

    status: Literal["sensitive_number", "not_a_holding", "ask_kind"]


class HoldingSavedResponse(BaseModel):
    """✅ on a holding draft: saved, as a new holding or a new amount of one."""

    status: Literal["saved"]
    holding_id: str
    is_update: bool  # a new amount of an existing holding, not a new holding


class HoldingAddedResponse(BaseModel):
    """The web's Add form or "Jumlah baru", saved: the route reads the holding back."""

    status: Literal["saved"]
    holding_id: str


class HoldingDraftGoneResponse(BaseModel):
    """✅ on a draft already saved or dropped: a double tap saves once."""

    status: Literal["gone"]


class HoldingProblemResponse(BaseModel):
    """✅ on a draft Yosan won't keep as it is (a 409): `reason` says what the card needs."""

    status: Literal["problem"]
    reason: str
