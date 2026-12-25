"""The validated shapes Ava writes into its metadata tables.

These Pydantic models are the one schema both sides use (phase 4, "Validation
on both sides"): bad rows are refused here, before the database's own checks.
"""

import uuid
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ava.metadata.vocabulary import (
    ChatChannel,
    DocumentType,
    ErrorType,
    GradedBy,
    Grader,
    OwnerKind,
    Rating,
    RefusalReason,
    RequestKind,
    RequestStatus,
    StepKind,
    StepStatus,
)


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RequestRecord(_Record):
    request_id: uuid.UUID
    user_id: uuid.UUID
    business_id: uuid.UUID | None = None
    kind: RequestKind
    document_type: DocumentType | None = None
    status: RequestStatus
    refusal_reason: RefusalReason | None = None
    cache_hit: bool | None = None
    trace_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    updated_at: AwareDatetime
    channel: ChatChannel | None = None  # None: no caller said where (tables.py: requests)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if (self.status == RequestStatus.REFUSED) != (self.refusal_reason is not None):
            raise ValueError("a refusal reason is required exactly when the status is refused")
        if self.document_type is not None and self.kind != RequestKind.ATTACH:
            raise ValueError("only an attach request carries a document type")
        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("finished_at is before started_at")
        return self


class StepRecord(_Record):
    step_id: uuid.UUID
    request_id: uuid.UUID
    attempt: int = Field(ge=1)
    step_kind: StepKind
    status: StepStatus
    error_type: ErrorType | None = None
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    model: str | None = None
    estimated_cost_microusd: int = Field(default=0, ge=0)
    started_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _check_error(self) -> Self:
        if (self.status == StepStatus.FAILED) != (self.error_type is not None):
            raise ValueError("an error type is required exactly when the step failed")
        return self


class FeedbackRecord(_Record):
    request_id: uuid.UUID
    rating: Rating
    updated_at: AwareDatetime


class GradeRecord(_Record):
    grade_id: uuid.UUID
    request_id: uuid.UUID
    grader: Grader
    graded_by: GradedBy
    passed: bool
    score: int | None = None
    updated_at: AwareDatetime


class Owner(_Record):
    """Whose data a deletion removes: one person's personal records, or one business's."""

    kind: OwnerKind
    owner_id: uuid.UUID


def as_row(record: _Record, schema_version: int) -> dict[str, object]:
    """The record as a table row, stamped with the schema version."""
    return {**record.model_dump(), "schema_version": schema_version}
