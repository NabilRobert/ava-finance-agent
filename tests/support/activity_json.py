"""The admin activity page's JSON (GET /v1/admin/activity), as the tests read it.

The shapes follow the response models in src/ava/api/activity_models.py (ActivityResponse and
the models under it), cut down to the fields the tests read. A request's details differ by
kind and leave out what is missing; these list them all as plain keys, because each test
reads only the details its request has, and a missing one fails it with a KeyError.
"""

from typing import TypedDict


class ShownPersonJson(TypedDict):
    """A person shown by name, on their agreement's terms (ShownPersonResponse)."""

    user_id: str
    display_name: str | None  # None unless they agreed the operator sees names
    username: str | None
    can_fix: bool


class StepJson(TypedDict):
    """One step of a request (StepResponse)."""

    step_kind: str
    status: str


class GradeJson(TypedDict):
    """One grader's verdict on a request (GradeResponse)."""

    grader: str
    passed: bool


class DetailsJson(TypedDict):
    """What a request may show in full (ThreadDetailsResponse or DraftDetailsResponse)."""

    message: str | None  # the person's message; None when nothing was kept
    read: dict[str, object]  # what Yosan read from a message
    answer: str  # Yosan's answer to a question, cut short
    outcome: str | None  # the draft's outcome; None while it waits
    channel: str
    confirm_request_id: str | None  # the request that saved its draft; None if none did
    entry: dict[str, object]  # the saved entry as it is now
    draft: dict[str, object]  # the draft still waiting


class RequestActivityJson(TypedDict):
    """One request on the page (RequestActivityResponse)."""

    request_id: str
    kind: str
    status: str
    channel: str | None  # telegram, web or whatsapp; None: not known (before migration 0069)
    who: str | None  # a short tag from the user id; None once the person was deleted
    person: ShownPersonJson | None  # None unless they may show by name
    steps: list[StepJson]
    grades: list[GradeJson]
    details: DetailsJson
    ai_group: str | None  # whether the AI answered (D150); None for anything but a question


class GradeRateJson(TypedDict):
    """How often one grader passed (GradeRateResponse)."""

    grader: str
    graded: int
    passed: int


class SummaryJson(TypedDict):
    """The totals over the period (ActivitySummaryResponse)."""

    grades: list[GradeRateJson]


class PersonActivityJson(TypedDict):
    """One person's counts (PersonActivityResponse)."""

    who: str
    user_id: str
    person: ShownPersonJson | None  # None unless they may show by name
    requests: int
    saved: int
    refused: int
    failed: int


class AiGroupCountJson(TypedDict):
    """One group's count in the window (AiGroupCountResponse)."""

    group: str
    count: int
    in_share: bool


class PlanTopicCountJson(TypedDict):
    """One plan topic's counts (PlanTopicCountResponse)."""

    topic: str
    answered: int
    picked: int
    to_model: int


class PlanQuestionsJson(TypedDict):
    """How plan messages were answered (PlanQuestionsResponse)."""

    since_day: str
    topics: list[PlanTopicCountJson]


class AiShareJson(TypedDict):
    """The questions that needed the AI, by group, and the drafts' line (AiShareResponse)."""

    groups: list[AiGroupCountJson]
    drafts: int
    drafts_with_ai: int
    plan_questions: PlanQuestionsJson | None  # None: a person or a channel is picked


class ActivityJson(TypedDict):
    """The whole page (ActivityResponse)."""

    summary: SummaryJson
    ai_share: AiShareJson
    people: list[PersonActivityJson]
    requests: list[RequestActivityJson]


class RunCursorJson(TypedDict):
    """Where a page of the run history ends (RunCursor)."""

    started_at: str
    request_id: str


class ActivityHistoryJson(TypedDict):
    """A page of the run history (ActivityHistoryResponse)."""

    requests: list[RequestActivityJson]
    next_cursor: RunCursorJson | None  # None: nothing older matches
