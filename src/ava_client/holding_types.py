"""The answers of Yosan's holding routes (D51, D54, D55, D61), one TypedDict each.

Each mirrors the Pydantic model of the same name in src/ava/api/holding_models.py (or
src/ava/api/assets.py and holding_deletion.py). The client methods that return them, and the
unions of what each request may answer, are in holdings.py beside this; the bot reads these.
"""

from typing import Literal, NotRequired, TypedDict


class RefusedResponse(TypedDict):
    """Yosan's refusal: the person isn't let in, assets are off, or a limit is reached."""

    status: Literal["refused"]
    reason: str  # Yosan's RefusalReason, as `assets_off` or `too_many_holdings`
    request_id: NotRequired[str]  # only on a recorded request (a draft or a ✅)


class FailedResponse(TypedDict):
    """A recorded request that broke on Yosan's side."""

    request_id: str
    status: Literal["failed"]
    detail: str


class ProblemResponse(TypedDict):
    """A value Yosan won't keep, or no such draft or kind: `detail` says which."""

    detail: str


class AssetsNoticeResponse(TypedDict):
    """The assets notice's current version and its text (Markdown) in one language."""

    version: int
    language: str
    text: str


class AssetsChoiceResponse(TypedDict):
    """Whether assets are on, and the person's last choice."""

    is_on: bool
    notice_version: int  # the current notice's: switching on must name it
    chosen_at: str | None  # ISO time; None when they never chose
    channel: str | None  # web or bot; None when they never chose


class AssetsChosenResponse(TypedDict):
    """The choice as kept."""

    is_on: bool
    notice_version: int


class HoldingDraftChange(TypedDict, total=False):
    """What to change on a holding draft before ✅; anything left out stays as it is."""

    kind: str
    custom_kind_id: str  # one of the person's own kinds (D61)
    side: str
    name: str
    description: str
    unit: str
    amount_minor: int
    holding_id: str  # which holding an update is for
    purchase_price_minor: int
    purchase_currency: str
    purchase_on: str  # an ISO date
    yearly_rate_bps: int


class HoldingDraftResponse(TypedDict):
    """A holding draft's card: the draft with the person's changes, and what it still needs."""

    status: Literal["draft"]
    draft_id: str
    holding_id: str | None  # the holding an update is for; None for a new one
    side: str
    kind: str | None  # None until the person picks it
    custom_kind_id: str | None  # one of the person's own kinds; None for a fixed kind
    custom_kind_name: str | None
    name: str
    description: str | None
    unit: str
    amount_minor: int | None  # None until typed
    previous_amount_minor: int | None  # an update's amount before it; None for a new one
    on_day: str  # an ISO date
    needs: list[str]  # "kind" and "amount_minor", while missing


class HoldingChoiceResponse(TypedDict):
    """One of several open holdings a message's name matched."""

    holding_id: str
    name: str


class HoldingDraftReadResponse(HoldingDraftResponse):
    """A message read as a holding draft, and the holdings to pick from when several match."""

    request_id: str  # a draft is a recorded request
    which_holding: list[HoldingChoiceResponse]  # empty unless several holdings match
    left_out: list[str]  # the message's other holdings, each to be sent on its own


class DraftNotReadResponse(TypedDict):
    """A message that made no draft: a card or account number (nothing is kept), no holding,
    or a message that may be spending or a holding."""

    request_id: str
    status: Literal["sensitive_number", "not_a_holding", "ask_kind"]


class HoldingSavedResponse(TypedDict):
    """✅ saved the draft, as a new holding or a new amount of one."""

    request_id: str
    status: Literal["saved"]
    holding_id: str
    is_update: bool


class HoldingDraftGoneResponse(TypedDict):
    """✅ on a draft already saved or dropped."""

    request_id: str
    status: Literal["gone"]


class HoldingProblemResponse(TypedDict):
    """✅ on a draft Yosan won't keep as it is: `reason` says what it needs."""

    status: Literal["problem"]
    reason: str


class StatusResponse(TypedDict):
    """A change with nothing more to say than that it happened."""

    status: Literal["discarded", "reminded"]


class CustomKindLookResponse(TypedDict):
    """One of the person's own kinds as the worth's breakdown draws it."""

    kind_id: str
    name: str
    side: str
    colour: str
    icon: str
    is_liquid: bool  # counted as liquid on the Assets page (D95)


class CustomKindResponse(CustomKindLookResponse):
    """One of the person's own kinds, with how many holdings are of it."""

    holding_count: int


class HoldingKindsResponse(TypedDict):
    """Every kind a holding may take, and the looks a new one of the person's may take."""

    fixed: dict[str, list[str]]  # each side's fixed kinds
    custom: list[CustomKindResponse]  # the person's own, A to Z
    colours: list[str]
    icons: list[str]
    max_custom: int


class KindResponse(TypedDict):
    """A kind just added or changed."""

    kind: CustomKindResponse


class WorthLineResponse(TypedDict):
    """One holding's line in the worth."""

    holding_id: str
    side: str
    kind: str
    name: str
    unit: str
    amount_minor: int  # the holding's own amount, in minor units of its unit
    amount_on: str  # an ISO date
    value: int | None  # in whole home-currency units; None with no price yet
    price: str | None  # per whole unit, a decimal as text; None with no price
    price_at: str | None  # an ISO time; None with no price
    price_source: str | None
    is_estimate: bool
    yearly_rate_bps: int | None
    is_stale: bool
    custom_kind_id: str | None
    is_liquid: bool  # counted as liquid (D95); false for what is owed


class WorthResponse(TypedDict):
    """The total and its lines, with every one of the person's own kinds."""

    day: str  # an ISO date
    home_currency: str
    owned: int
    owed: int
    net: int
    excluded: int  # holdings left out for want of a price
    liquid: int  # of `owned`, what can be spent now or sold within days (D95)
    not_liquid: int  # the rest of `owned`
    lines: list[WorthLineResponse]
    custom_kinds: list[CustomKindLookResponse]
    price_credit: str


class HoldingDeletionResponse(TypedDict):
    """What deleting would take, and any deletion already asked."""

    count: int
    since: str | None  # an ISO date: when the first was added; None with no holdings
    delete_after: str | None  # an ISO time when a deletion is asked; None otherwise
    would_delete_on: str  # an ISO date: the day it would happen if asked now


class DeletionAskedResponse(TypedDict):
    """Assets are off; the holdings go after `delete_after`."""

    delete_after: str  # an ISO time
    delete_on: str  # an ISO date, where the person is


class DeletionUndoneResponse(TypedDict):
    """Whether a waiting deletion was cancelled."""

    cancelled: bool


class DeletionReminderResponse(TypedDict):
    """One person to remind, the day before their holdings are deleted."""

    user_id: str
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    delete_on: str  # an ISO date, on their own clock
