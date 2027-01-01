"""The entry routes' JSON answers, as the tests read them.

They mirror the response models in src/ava/api/draft_models.py field for field. A test
that drafts or confirms through the API reads the answer through one of these, so a
typo in a field name fails the type check instead of the run. They can give way to
ava_client's TypedDicts once it mirrors the entry answers.
"""

from typing import NotRequired, TypedDict


class PaidLoanJson(TypedDict):
    """The loan a draft pays (PaidLoanResponse)."""

    holding_id: str
    name: str
    before_minor: int
    lowered_by_minor: int
    after_minor: int
    typed_later_on: str | None


class LoanChoiceJson(TypedDict):
    """One of the loans a payment may be for (LoanChoiceResponse)."""

    holding_id: str
    name: str
    left_minor: int


class OtherCurrencyLoanJson(TypedDict):
    """A loan a payment can't lower (OtherCurrencyLoanResponse)."""

    name: str
    currency: str


class LoweredLoanJson(TypedDict):
    """The loan a saved entry lowered (LoweredLoanResponse)."""

    name: str
    left_minor: int


class EntryDraftJson(TypedDict):
    """A new draft, from a message or the web's form (DraftResponse).

    A message that became no draft answers with only request_id, status and `why`
    (DraftNoteResponse); the tests that expect one read `why` with .get().
    """

    request_id: str
    status: str  # "draft", or "choose_amount" while no amount is sure
    draft_id: str
    transaction_name: str
    amount_minor: int | None  # None while the person must choose one of amount_choices
    amount_choices: list[int] | None
    currency: str
    direction: str
    category: str | None
    category_choices: list[str]
    occurred_on: str
    occurred_time: str | None
    is_changed: bool
    # A message's draft only: True when "25rb" was read as rupiah for a yen-home person.
    confirm_currency: NotRequired[bool | None]
    # A named bare amount only: True when its photo waited in the front end's memory.
    photo_was_waiting: NotRequired[bool | None]
    why: NotRequired[str | None]  # an unreadable message only: what made it so
    loan: NotRequired[PaidLoanJson | None]  # only when it pays one of the person's loans
    loan_choices: NotRequired[list[LoanChoiceJson] | None]  # only while several fit
    loan_in_other_currency: NotRequired[OtherCurrencyLoanJson | None]


class SavedEntryJson(TypedDict):
    """The confirm's answer once the entry is kept (SavedEntryResponse)."""

    request_id: str
    status: str  # "saved"
    entry_id: str
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: str
    occurred_time: str | None
    direction: str
    category: str | None
    saved_at: str
    tip: str | None  # a tip the chat adds under the save (D152)
    loan: NotRequired[LoweredLoanJson | None]  # only when the save lowered one
    is_loan_left_alone: NotRequired[bool | None]  # the draft's loan was gone by the save


class ReceiptJson(TypedDict):
    """One receipt on a listed entry: what it is, never what it says (ReceiptResponse)."""

    attachment_id: str
    entry_id: str
    media_type: str
    size_bytes: int
    created_at: str


class ListedEntryJson(TypedDict):
    """One entry on the list (ListedEntry)."""

    entry_id: str
    transaction_name: str
    amount_minor: int
    currency: str
    occurred_on: str
    occurred_time: str | None
    direction: str
    category: str | None
    saved_at: str
    edited_at: str | None  # None until the entry is changed after saving
    receipts: list[ReceiptJson]


class EntriesJson(TypedDict):
    """An owner's entries, newest first, with totals over every match (EntriesResponse)."""

    entries: list[ListedEntryJson]
    totals_minor_units: dict[str, dict[str, int]]  # {"spending": {"IDR": 350000}}
    is_truncated: bool
