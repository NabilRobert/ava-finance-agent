"""The admin's activity page as JSON shapes (Proses Yosan, D33): GET /v1/admin/activity.

The work that builds the page (src/ava/activity/) returns these models, and the route sets
ActivityResponse as its `response_model`. The ledger's own answers, which a request's details
reuse (EntryResponse), are in ledger_models.py beside this. Unlike those, these moments keep
Pydantic's own form, ending in "Z", as the activity route always wrote them.
"""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, JsonValue

from ava.activity.ai_groups import AiGroup
from ava.api.ledger_models import EntryResponse
from ava.metadata.vocabulary import (
    ChatChannel,
    ErrorType,
    GradedBy,
    Grader,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)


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
    # The draft's outcome (DraftOutcome: pending while it waits, saved or discarded); None when
    # none is recorded.
    outcome: str | None
    channel: ChatChannel  # where it was said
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
    channel: ChatChannel | None  # where it came in; None: not known (from before migration 0069)
    who: str | None  # a short tag from the user id; None once the person was deleted
    person: ShownPersonResponse | None  # None unless they may show by name
    for_business: bool
    steps: list[StepResponse]
    grades: list[GradeResponse]
    details: RequestDetails | None  # None unless the request may show in full
    ai_group: AiGroup | None  # whether the AI answered (D150); None for anything but a question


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


class RunCursor(BaseModel):
    """Where a page of the run history ends: its last request, by start and id. The next
    page lists what started before it, in the order of index requests_started_at (0062)."""

    started_at: datetime
    request_id: uuid.UUID


class ActivityHistoryResponse(BaseModel):
    """A page of the run history (the Logs page): requests newest first, at any age."""

    requests: list[RequestActivityResponse]
    next_cursor: RunCursor | None  # None: nothing older matches


class AiGroupCountResponse(BaseModel):
    group: AiGroup
    count: int
    in_share: bool  # small talk and unknown are shown but left out of the share (D150)


class PlanTopicCountResponse(BaseModel):
    # A PlanTopic value, "menu" (the menu was shown) or "unread" (a plan word went to the
    # model). A string, not the enum: days counted under a topic since renamed still show.
    topic: str
    answered: int  # read and answered by code at once
    picked: int  # picked from the menu
    to_model: int


class PlanQuestionsResponse(BaseModel):
    """How plan messages were answered (activity/plan_question_share.py): whole days on
    the admin's clock from since_day, with no person or channel to filter by."""

    since_day: date
    topics: list[PlanTopicCountResponse]  # most first; empty when none was counted


class AiShareResponse(BaseModel):
    """How many of the window's questions needed the AI, by group (activity/ai_share.py)."""

    groups: list[AiGroupCountResponse]  # every group, zeros included
    drafts: int
    drafts_with_ai: int  # drafts whose category a model was asked for
    plan_questions: PlanQuestionsResponse | None  # None: a person or a channel is picked


class ActivityResponse(BaseModel):
    """Proses Yosan: the window's summary, its people and its latest requests."""

    since: datetime
    monthly_budget_usd: float
    summary: ActivitySummaryResponse
    ai_share: AiShareResponse  # the window, person and channel picked; not the other filters
    people: list[PersonActivityResponse]
    requests: list[RequestActivityResponse]
