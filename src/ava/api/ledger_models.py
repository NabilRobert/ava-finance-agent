"""The ledger's answers as JSON shapes: categories, saved entries, fixes, totals, receipts and
the admin's activity page. Each route sets one as its `response_model`, so the API documents
it and a field is named once.

The work that builds an answer (src/ava/entries/, src/ava/activity/) returns these models
too, so the shape isn't written twice. This module imports nothing from FastAPI or the
routes, which keeps that import one-way. The bot and the web read the same shapes as
TypedDicts in src/ava_client/.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue, PlainSerializer

from ava.entries.totals import Grain
from ava.metadata.vocabulary import (
    EntryDirection,
    ErrorType,
    GradedBy,
    Grader,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)

# A moment written as Python's isoformat ("…+00:00"), as the routes with no response model
# wrote it before these models. Pydantic's own form ends in "Z"; the activity route always
# went through Pydantic, so its models keep plain `datetime` and "Z".
type IsoMoment = Annotated[datetime, PlainSerializer(datetime.isoformat, return_type=str)]


class CustomCategoryResponse(BaseModel):
    """One of the owner's own categories (D60), as the pickers draw it."""

    category_id: uuid.UUID
    name: str
    direction: EntryDirection
    colour: str  # one of own_lists.COLOURS
    icon: str  # one of entries/custom_categories.ICONS


class CategoriesResponse(BaseModel):
    """Every category an entry may go in, and the looks a new one may take."""

    built_in: dict[EntryDirection, list[str]]  # the fixed list (D31), per direction
    custom: list[CustomCategoryResponse]
    colours: list[str]
    icons: list[str]
    max_custom: int  # how many of their own an owner may have


class CategoryAddedResponse(BaseModel):
    """A new category, its name capitalised and its look picked if none was given."""

    status: Literal["added"] = "added"
    category: CustomCategoryResponse


class CategoryChangedResponse(BaseModel):
    """The category after a rename, recolour or new icon."""

    status: Literal["changed"] = "changed"
    category: CustomCategoryResponse


class CategoryDeletedResponse(BaseModel):
    """The category is gone; `moved` entries now sit under the category the caller named."""

    status: Literal["deleted"] = "deleted"
    moved: int


class DeletedResponse(BaseModel):
    """The entry or receipt is gone."""

    status: Literal["deleted"] = "deleted"


class AttachedResponse(BaseModel):
    """A receipt kept on its entry (entries/attach.py). A refusal or failure comes back as
    the recorder writes it (ava/recorded.py), with the HTTP status its reason maps to."""

    request_id: uuid.UUID
    attachment_id: uuid.UUID
    status: Literal["attached"] = "attached"


class EntryResponse(BaseModel):
    """A saved entry as the list shows it: the columns of entries/search.py's ENTRY_COLUMNS."""

    entry_id: uuid.UUID
    transaction_name: str
    amount_minor: int  # whole rupiah or yen; cents only for currencies that have them (D39)
    currency: str  # IDR or JPY today (parsing/amount.py: Currency)
    occurred_on: date
    occurred_time: str | None  # "19:30"; None on entries from before migration 0028
    direction: EntryDirection
    category: str | None  # None until one is picked ("Pilih kategori")
    saved_at: IsoMoment | None  # None on entries from before migration 0024
    edited_at: IsoMoment | None  # None until the entry is first changed


class EntryChangedResponse(BaseModel):
    """The entry after the person's change."""

    status: Literal["changed"] = "changed"
    entry: EntryResponse


class FieldChangeResponse(BaseModel):
    """One field the admin fixed: its value before and after. An amount stays a number;
    a day or a time is text."""

    before: str | int | None  # None: the field was empty before the fix (no category, no time)
    after: str | int | None  # None: the fix emptied the field


class EntryFixedResponse(BaseModel):
    """The admin's fix to someone's entry, and whom to tell about it on Telegram."""

    status: Literal["fixed"] = "fixed"
    entry: EntryResponse  # the entry after the fix
    changes: dict[str, FieldChangeResponse]  # by field name; empty when nothing changed
    owner_user_id: uuid.UUID
    telegram_user_id: int | None  # None for someone without Telegram (WhatsApp only)
    language: str | None  # None until they pick one: the bot's default


class PeriodTotalResponse(BaseModel):
    """Money in one day, month or year of the range, for one direction and currency."""

    period: str  # "2026-12-08", "2026-12" or "2026" (entries/totals.py: PERIOD_FORMAT)
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen; cents only for currencies that have them (D39)


class CategoryTotalResponse(BaseModel):
    """Money in one category over the range, for one direction and currency."""

    category: str | None  # None: the entries with no category yet
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen (D39)


class TotalsResponse(BaseModel):
    """Wawasan's bars and category list for a range of days."""

    grain: Grain
    periods: list[PeriodTotalResponse]
    categories: list[CategoryTotalResponse]
    first_day: date | None  # the oldest entry's day, where "all time" starts; None: no entries


class EntryCountResponse(BaseModel):
    """How many entries a range holds, for one direction and currency."""

    direction: EntryDirection
    currency: str
    entries: int
    uncategorised: int  # of those, how many have no category


class WeekdayTotalResponse(BaseModel):
    """Money on one weekday over the range, for one direction and currency."""

    weekday: int  # 1 is Monday, 7 is Sunday, as ISO counts
    direction: EntryDirection
    currency: str
    total_minor: int  # whole rupiah or yen (D39)


class HighlightsResponse(BaseModel):
    """Wawasan's highlights for a range: counts, the biggest entries and money per weekday."""

    counts: list[EntryCountResponse]
    biggest: list[EntryResponse]  # the largest few per direction and currency, largest first
    weekdays: list[WeekdayTotalResponse]


# The admin's activity page (Proses Yosan, D33): src/ava/activity/. Its moments end in "Z".


class ShownEntryResponse(EntryResponse):
    """A saved entry in a request's details, its moments in the activity route's "Z" form."""

    saved_at: datetime | None  # None on entries from before migration 0024
    edited_at: datetime | None  # None until the entry is first changed


class ShownPersonResponse(BaseModel):
    """Someone whose requests may show in full: the admin, or a person on agreement v3."""

    user_id: uuid.UUID
    display_name: str | None  # None unless they agreed the operator sees names (v5, D48)
    username: str | None  # the Telegram @name, on the same terms; None without one
    can_fix: bool  # the admin may fix their entries: they're on the newest agreement


def _is_missing(value: object) -> bool:
    return value is None


# A part of a request that wasn't found is left out of the answer, never sent as null.
LEFT_OUT_IF_MISSING = Field(default=None, exclude_if=_is_missing)


class ThreadDetailsResponse(BaseModel):
    """A request in full from the chat thread (activity/details.py): what was said, and the
    entry or the waiting draft it became."""

    message: str | None  # the person's message; None when nothing was kept
    read: dict[str, JsonValue] | None = LEFT_OUT_IF_MISSING  # what Yosan read (READ_FIELDS)
    answer: str | None = LEFT_OUT_IF_MISSING  # Yosan's answer to a question, cut short
    outcome: str | None  # the draft's outcome (DraftOutcome); None while it waits
    channel: str  # where it was said (ChatChannel)
    confirm_request_id: uuid.UUID | None  # the request that saved its draft; None if none did
    entry: ShownEntryResponse | None = LEFT_OUT_IF_MISSING  # once the draft was saved
    # The draft as entries/draft_changes.py: shown_draft writes it, the admin's changes in.
    draft: dict[str, JsonValue] | None = LEFT_OUT_IF_MISSING


class DraftDetailsResponse(BaseModel):
    """A request from outside the thread (the web form, a receipt): its waiting draft only."""

    draft: dict[str, JsonValue]  # as entries/draft_changes.py: shown_draft writes it


type RequestDetails = ThreadDetailsResponse | DraftDetailsResponse


class StepResponse(BaseModel):
    """One step of a request: a row of metadata/tables.py's `steps`."""

    step_id: uuid.UUID
    request_id: uuid.UUID
    attempt: int
    step_kind: StepKind
    status: StepStatus
    error_type: ErrorType | None  # None unless the step failed
    latency_ms: int
    input_tokens: int
    output_tokens: int
    model: str | None  # None for a step that called no model
    estimated_cost_microusd: int
    started_at: datetime
    updated_at: datetime


class GradeResponse(BaseModel):
    """One grade of a request: a row of metadata/tables.py's `grades`."""

    grade_id: uuid.UUID
    request_id: uuid.UUID
    grader: Grader
    graded_by: GradedBy
    passed: bool
    score: int | None  # the judge's 1-5; None for a fixed check
    updated_at: datetime


class RequestActivityResponse(BaseModel):
    """One request on the page: metadata, and its content only where it may show."""

    request_id: uuid.UUID
    kind: RequestKind
    status: RequestStatus
    refusal_reason: RefusalReason | None  # None unless it was refused
    cache_hit: bool | None  # None for a request that doesn't look in the answer cache
    started_at: datetime
    latency_ms: int | None  # None while it hasn't finished
    trace_id: str | None  # None when no trace was recorded
    who: str | None  # a short tag from the user id; None once the person was deleted
    person: ShownPersonResponse | None  # None unless they may show by name
    for_business: bool
    steps: list[StepResponse]
    grades: list[GradeResponse]
    details: RequestDetails | None  # None unless the request may show in full


class RequestCountResponse(BaseModel):
    """How many requests of one kind ended in one status."""

    kind: RequestKind
    status: RequestStatus
    count: int


class GradeRateResponse(BaseModel):
    """How one grader judged the window's requests."""

    grader: Grader
    graded: int
    passed: int
    average_score: float | None  # None for a fixed check, which gives no score


class ActivitySummaryResponse(BaseModel):
    """The window at a glance."""

    requests: list[RequestCountResponse]
    refusals: dict[str, int]  # by refusal reason
    cost_microusd: int
    spent_this_month_microusd: int
    answer_median_ms: int | None  # None when no question was answered
    cache_hits: int
    asks: int
    grades: list[GradeRateResponse]
    feedback: dict[str, int]  # by rating: "up" or "down"


class PersonActivityResponse(BaseModel):
    """One person's requests in the window, counted."""

    who: str  # a short tag from the user id
    user_id: uuid.UUID
    person: ShownPersonResponse | None  # None unless they may show by name
    requests: int
    saved: int
    refused: int
    failed: int


class ActivityResponse(BaseModel):
    """Proses Yosan: the window's summary, its people and its latest requests."""

    since: datetime
    monthly_budget_usd: float
    summary: ActivitySummaryResponse
    people: list[PersonActivityResponse]
    requests: list[RequestActivityResponse]
