"""The shapes of the entry routes' answers (api/entries.py): drafts, saved entries, lists.

Each is the route's `response_model`, so FastAPI documents it. A route that answers with a
JSONResponse (a recorded request's result, a refusal) skips the model on the way out, so
its model only documents the shape. ava_client mirrors each one as a TypedDict of the
same name (ava_client/drafts.py).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ava.entries.chat_tip_kinds import ChatTip
from ava.entries.draft_changes import DraftProblem


class ResponseModel(BaseModel):
    """A response's shape. A field the route sends but the model leaves out fails in the
    tests, instead of quietly disappearing from the wire."""

    model_config = ConfigDict(extra="forbid")


class PaidLoanResponse(ResponseModel):
    """The loan a draft pays (D162): what is left now, and once the draft is saved."""

    holding_id: str
    name: str
    before_minor: int  # in the draft's currency, as the two below
    lowered_by_minor: int  # the whole payment, unless the person chose another amount
    after_minor: int
    # The day its amount was typed, when that is after the payment, so the loan stays as it is.
    typed_later_on: str | None  # "2026-12-16"


class LoanChoiceResponse(ResponseModel):
    """One of the loans a payment may be for (D162)."""

    holding_id: str
    name: str
    left_minor: int  # in the draft's currency


class OtherCurrencyLoanResponse(ResponseModel):
    """The loan a payment fits but can't lower, being in another currency (D162)."""

    name: str
    currency: str  # the loan's


class ShownDraftResponse(ResponseModel):
    """A draft as the front ends show it, with its ✅ / ✏️ buttons: the answer to a change."""

    status: Literal["draft", "choose_amount"]  # choose_amount: no amount is sure yet
    draft_id: str
    transaction_name: str
    amount_minor: int | None  # None while the person must choose one of amount_choices
    amount_choices: list[int] | None
    currency: str
    direction: str
    category: str | None
    category_choices: list[str]  # what the category may change to
    occurred_on: str  # "2026-12-16"
    occurred_time: str | None  # "19:30"; None on drafts from before migration 0028
    is_changed: bool  # the person changed it since Yosan read it
    loan: PaidLoanResponse | None = None  # None: it pays none of the person's loans
    # Several loans fit: the person picks one (`loan_id`), or neither, before it can be saved.
    loan_choices: list[LoanChoiceResponse] | None = None  # None: nothing to pick
    # None: no loan, or several, in another currency than the payment.
    loan_in_other_currency: OtherCurrencyLoanResponse | None = None


class DraftResponse(ShownDraftResponse):
    """A new draft, from a message or the web's form."""

    request_id: str
    # A message's draft only: True when "25rb" was read as rupiah for a yen-home person.
    confirm_currency: bool | None = None
    # D156: the kind line to show above the draft, when its words call for one; None: none.
    kind_line: str | None = None
    # A named bare amount only: its photo waited in the front end's memory (D112).
    photo_was_waiting: bool | None = None


class DraftNoteResponse(ResponseModel):
    """A message that became no draft to show: a card number, not an entry, unreadable, a
    bare amount waiting for its name, or that wait cancelled (D112, entries/name_wait.py)."""

    request_id: str
    status: Literal[
        "sensitive_number", "not_an_entry", "unreadable", "needs_name", "name_cancelled"
    ]
    why: str | None = None  # unreadable only: what made it so
    # needs_name only: the waiting draft's id, which a front end keys a waiting photo by.
    draft_id: str | None = None
    # D156: the kind line to show above the note, when its words call for one; None: none.
    kind_line: str | None = None
    # not_an_entry only, D158: Ask answers it as a complaint about Yosan, so a chat asks no
    # other reader first; None: it isn't one, or its rule is off.
    is_complaint: bool | None = None


class RefusalResponse(ResponseModel):
    """A request the gates refused, and why (a RefusalReason's value)."""

    request_id: str | None = None  # None for a refused read, which records nothing
    status: Literal["refused"]
    reason: str


class FailedResponse(ResponseModel):
    """A request that broke on Yosan's side; `detail` says what to do."""

    request_id: str
    status: Literal["failed"]
    detail: str


class LoweredLoanResponse(ResponseModel):
    """The loan a saved entry lowered (D162)."""

    name: str
    left_minor: int  # what is left of it, in the entry's currency


class SavedEntryResponse(ResponseModel):
    """The confirm's answer once the entry is kept."""

    request_id: str
    status: Literal["saved"]
    entry_id: str
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: str
    occurred_time: str | None  # None when the draft had no time
    direction: str
    category: str | None
    saved_at: str  # in the person's own time zone, to the minute
    tip: ChatTip | None = None  # a tip the chat adds under the save (D152); None for most
    loan: LoweredLoanResponse | None = None  # None: the save lowered no loan
    # True: the loan its draft showed was gone by then, so only the spending was saved.
    is_loan_left_alone: bool | None = None


class GoneEntry(ResponseModel):
    """The entry a gone draft was saved as, while it still exists."""

    transaction_name: str
    amount_minor: int
    currency: str


class DraftOutcomeResponse(ResponseModel):
    """What became of a draft in the person's Ask thread (D116)."""

    # None: still waiting, ran out, or not a draft this person's thread knows.
    outcome: Literal["saved", "discarded"] | None


class GoneDraftResponse(ResponseModel):
    """A draft that is no longer waiting, with what became of it when the thread knows."""

    request_id: str | None = None  # set when a confirm found it gone
    status: Literal["draft_not_found"]
    outcome: Literal["saved", "discarded"] | None = None  # None: the thread never saw it
    entry: GoneEntry | None = None  # None unless it was saved and the entry still exists
    detail: str | None = None  # set when turning it down found it gone


class DraftProblemResponse(ResponseModel):
    """A change or a confirm that can't go ahead."""

    request_id: str | None = None  # set when a confirm was refused
    status: DraftProblem


class DiscardedResponse(ResponseModel):
    """The person turned the draft down."""

    status: Literal["discarded"]


# What drafting a message or the form can answer.
type DraftAnswer = DraftResponse | DraftNoteResponse | RefusalResponse | FailedResponse
# What confirming a draft can answer.
type ConfirmAnswer = (
    SavedEntryResponse | GoneDraftResponse | DraftProblemResponse | RefusalResponse | FailedResponse
)


class ReceiptResponse(ResponseModel):
    """One receipt on a listed entry: what it is, never what it says."""

    attachment_id: str
    entry_id: str
    media_type: str
    size_bytes: int
    created_at: str


class ListedEntry(ResponseModel):
    """One entry on the web's list."""

    entry_id: str
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: str
    occurred_time: str | None  # None on entries from before migration 0028
    direction: str
    category: str | None
    saved_at: str
    edited_at: str | None  # None until the entry is changed after saving
    receipts: list[ReceiptResponse]


class EntriesResponse(ResponseModel):
    """An owner's entries, newest first, with totals over every matching entry."""

    entries: list[ListedEntry]
    # Minor units per direction, then per currency: {"spending": {"IDR": 350000}}.
    totals_minor_units: dict[str, dict[str, int]]
    is_truncated: bool  # more entries matched than one page shows


class MonthTotal(ResponseModel):
    """One month's sum in one direction and currency."""

    month: str  # "2026-12"
    direction: str
    currency: str
    total_minor: int


class MonthlyResponse(ResponseModel):
    """Sums per month for the web's chart, from `since` on."""

    since: str  # the first day counted, "2026-01-01"
    months: list[MonthTotal]
