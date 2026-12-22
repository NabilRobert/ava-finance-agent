"""What a holding change may be, and the checks it passes (D55, D61, slice A3).

A change comes from a draft's ✏️ or buttons (confirm.py: change_holding_draft) or from the
web's holding drawer (edits.py, saves.py); both send a HoldingDraftChange and run
check_change on the holding as it would read. refit_unit is what a kind pick on a draft
does to a unit that no longer fits.
"""

import uuid
from collections.abc import Mapping

from pydantic import BaseModel

from ava.holdings.asset_units import CURRENCY_DIGITS, METAL_OF_KIND, UNITS, is_priced, unit_fits
from ava.holdings.draft_types import HoldingDraft, HoldingDraftChanges
from ava.holdings.fields import AmountMinor, YearlyRate
from ava.holdings.kind_choice import check_kind_side
from ava.lists.change_problems import ChangeProblemError
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.identifiers import holding_text_is_sensitive
from ava.request.fields import BoundedDay, HoldingDescription, HoldingName


class HoldingDraftChange(BaseModel):
    """What ✏️ or a button may change. Each field left out stays as it was.

    The limits are the web form's (`holding_fields`), so a name with a NUL or an amount past
    bigint is a 422 here instead of a 500 from Postgres at ✅."""

    kind: HoldingKind | None = None
    custom_kind_id: uuid.UUID | None = None  # one of the person's own kinds (D61)
    side: HoldingSide | None = None
    name: HoldingName | None = None
    description: HoldingDescription | None = None
    unit: str | None = None
    amount_minor: AmountMinor | None = None
    holding_id: uuid.UUID | None = None  # which holding an update is for
    purchase_price_minor: AmountMinor | None = None
    purchase_currency: str | None = None
    purchase_on: BoundedDay | None = None
    yearly_rate_bps: YearlyRate | None = None

    def as_json(self) -> HoldingDraftChanges:
        return HoldingDraftChanges(**self.model_dump(mode="json", exclude_none=True))


def check_change(change: HoldingDraftChange, merged: Mapping[str, object]) -> None:
    """The checks every holding change passes, from a draft or the web (slice A3).

    `merged` is the draft or holding with the change applied. The rate is read from it, not
    only from the change, so a rate set earlier is refused when the kind later becomes gold."""
    for text in (change.name, change.description):
        if text is not None and holding_text_is_sensitive(text):
            raise ChangeProblemError("sensitive_number")
    if change.unit is not None and change.unit not in UNITS:
        raise ChangeProblemError("unknown_unit")
    if change.purchase_currency is not None and change.purchase_currency not in CURRENCY_DIGITS:
        raise ChangeProblemError("unknown_unit")  # a price is paid in money, never in a metal
    rate = change.yearly_rate_bps
    if rate is None:
        rate = merged.get("yearly_rate_bps")
    kind = merged.get("kind")
    if rate is not None and kind is not None and is_priced(HoldingKind(kind)):
        raise ChangeProblemError("rate_on_a_priced_holding")  # a fetched price already moves
    kind_or_side_sent = change.kind is not None or change.side is not None
    side = merged.get("side")
    if kind_or_side_sent and kind is not None and side is not None:
        # Only when one is sent, so a holding saved before this check stays editable.
        check_kind_side(HoldingKind(kind), HoldingSide(side))


def refit_unit(merged: HoldingDraft, home: str) -> HoldingDraftChanges:
    """What a kind pick changes when the draft's unit no longer fits the new kind: the kind's
    own unit (grams for gold and silver, home currency for a money kind left in grams) and
    no amount, so the card asks for it again. Keeping the amount would misread it:
    "tabungan 5jt" picked as gold would be 5,000,000 mg, 5 kg of gold."""
    kind = merged.get("kind")
    unit = str(merged["unit"])
    if kind is None or unit_fits(HoldingKind(kind), unit, home):
        return {}
    metal = METAL_OF_KIND.get(HoldingKind(kind))
    if metal is not None:
        refitted = metal
    elif unit in CURRENCY_DIGITS:
        refitted = unit  # foreign currency picked on a home-currency draft: which one is unknown
    else:
        refitted = home
    return {"unit": refitted, "amount_minor": None}
