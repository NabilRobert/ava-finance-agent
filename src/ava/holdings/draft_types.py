"""A holding draft's shapes (D55): the person's changes to it, and the holding it would save.

drafts.py makes drafts, confirm.py changes and saves them, and the web's Add form
(saves.py) builds a HoldingDraft too; all of them pass these around.
"""

import uuid
from datetime import date
from typing import Required, TypedDict


class HoldingDraftChanges(TypedDict, total=False):
    """The person's changes to a draft before ✅, kept as JSON in holding_drafts.changes. A key
    holding None clears what the message gave (a refitted unit drops the amount)."""

    kind: str | None
    custom_kind_id: str | None  # one of the person's own kinds (D61), by id
    side: str
    name: str
    description: str | None
    unit: str
    amount_minor: int | None
    holding_id: str  # which holding an update is for
    purchase_price_minor: int
    purchase_currency: str
    purchase_on: str  # an ISO date: JSON has no dates
    yearly_rate_bps: int


class HoldingDraft(TypedDict, total=False):
    """A holding as a draft would save it: a holding_drafts row with its changes over it. The
    row gives Python values and the changes JSON's text, so an id may be either; the web's
    Add form builds one too."""

    draft_id: uuid.UUID
    user_id: Required[uuid.UUID]
    holding_id: uuid.UUID | str | None  # the holding an update is for; None for a new one
    side: Required[str]
    kind: Required[str | None]  # None until the person picks it
    custom_kind_id: uuid.UUID | str | None
    name: Required[str]
    description: str | None
    unit: Required[str]
    amount_minor: int | None  # None until typed
    amount_choices: None  # the column is the entry drafts'; a holding never offers choices
    on_day: Required[date]
    purchase_price_minor: int | None
    purchase_currency: str | None
    purchase_on: date | str | None
    yearly_rate_bps: int | None
    changes: HoldingDraftChanges | None  # the row's own; None until the person changes it
