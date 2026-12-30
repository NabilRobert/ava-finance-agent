"""The metadata tables, as SQLAlchemy Core tables: requests, steps, feedback, deletions,
the grades each request got (D33), and each price fetch (D53).

These are the only tables the pipeline's login can read (phase 4, section 1). The ingest
reads all but grades, which stay in Ava until the warehouse can delete them with their
owner.
Every row carries `schema_version`, so the warehouse can refuse a shape it
doesn't know, and `updated_at`, which the ingest's bookmark follows.

Money is never stored here. Estimated cost is whole micro-dollars (an
integer), so no float ever holds a price.
"""

from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values
from ava.metadata.code_rules import GUARD_RAILS, CodeRule, SwitchedBy
from ava.metadata.vocabulary import (
    ChatChannel,
    DocumentType,
    ErrorType,
    GradedBy,
    Grader,
    OwnerKind,
    PriceGroup,
    PriceSource,
    Rating,
    RefusalReason,
    RequestKind,
    RequestStatus,
    Route,
    StepKind,
    StepStatus,
)

SCHEMA_VERSION = 1


def _vocabulary(enum_class: type[StrEnum], name: str) -> Enum:
    """Stored as text with a CHECK constraint, so adding a value needs no type migration."""
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=stored_values,
    )


def _bookkeeping_columns() -> list[Column[object]]:
    return [
        Column("schema_version", Integer, nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    ]


requests = Table(
    "requests",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    # Null once a former member is deleted: the business keeps the row (phase 1).
    Column("user_id", Uuid, nullable=True),
    Column("business_id", Uuid, nullable=True),
    Column("kind", _vocabulary(RequestKind, "request_kind"), nullable=False),
    Column("document_type", _vocabulary(DocumentType, "document_type"), nullable=True),
    Column("status", _vocabulary(RequestStatus, "request_status"), nullable=False),
    Column("refusal_reason", _vocabulary(RefusalReason, "refusal_reason"), nullable=True),
    Column("cache_hit", Boolean, nullable=True),
    Column("trace_id", String(32), nullable=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    *_bookkeeping_columns(),
    CheckConstraint(
        "(status = 'refused') = (refusal_reason IS NOT NULL)",
        name="refusal_has_reason",
    ),
    CheckConstraint(
        "kind = 'attach' OR document_type IS NULL",
        name="document_type_only_on_attach",
    ),
)

steps = Table(
    "steps",
    metadata,
    Column("step_id", Uuid, primary_key=True),
    Column(
        "request_id",
        Uuid,
        ForeignKey("requests.request_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("attempt", Integer, nullable=False),
    Column("step_kind", _vocabulary(StepKind, "step_kind"), nullable=False),
    Column("status", _vocabulary(StepStatus, "step_status"), nullable=False),
    Column("error_type", _vocabulary(ErrorType, "error_type"), nullable=True),
    Column("latency_ms", Integer, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("model", String(80), nullable=True),
    Column("estimated_cost_microusd", BigInteger, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    *_bookkeeping_columns(),
    CheckConstraint("attempt >= 1", name="attempt_from_one"),
    CheckConstraint("(status = 'failed') = (error_type IS NOT NULL)", name="failure_has_error"),
)

feedback = Table(
    "feedback",
    metadata,
    Column(
        "request_id",
        Uuid,
        ForeignKey("requests.request_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("rating", _vocabulary(Rating, "rating"), nullable=False),
    *_bookkeeping_columns(),
)

grades = Table(
    "grades",
    metadata,
    Column("grade_id", Uuid, primary_key=True),
    Column(
        "request_id",
        Uuid,
        ForeignKey("requests.request_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("grader", _vocabulary(Grader, "grader"), nullable=False),
    Column("graded_by", _vocabulary(GradedBy, "graded_by"), nullable=False),
    Column("passed", Boolean, nullable=False),
    Column("score", Integer, nullable=True),  # the judge's 1-5; None for a fixed check
    *_bookkeeping_columns(),
    CheckConstraint("score IS NULL OR score BETWEEN 1 AND 5", name="score_one_to_five"),
)

# Where each request came in (migration 0069), for Yosan at work's channel tag. Its own
# table, not a column on `requests`: the ingest freezes the columns of the tables it reads
# (pipeline/ingest/run.py), so a new column there stops it, and the warehouse needs no
# channel. Like grades, the ingest doesn't read it. A request with no row here has no known
# channel: from before 0069 with no Ask exchange naming it, or started with no caller.
request_channels = Table(
    "request_channels",
    metadata,
    Column(
        "request_id",
        Uuid,
        ForeignKey("requests.request_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("channel", _vocabulary(ChatChannel, "request_channel"), nullable=False),
)

# Which path Ask's router took for each question (D112): the daily count leaves small talk
# out. Its own table for the reason request_channels is one (migration 0070).
request_routes = Table(
    "request_routes",
    metadata,
    Column(
        "request_id",
        Uuid,
        ForeignKey("requests.request_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("route", _vocabulary(Route, "request_route"), nullable=False),
    # Which kind of code answer it was (D157); None: the model's, a limit's refusal, or older.
    Column("rule", _vocabulary(CodeRule, "code_rule"), nullable=True),
    Index("request_routes_by_rule", "rule"),
)

# Each code rule's switch and its counts when it last changed (D157). No row: on, counting
# every answer. Numbers only: no text and no person.
code_rule_switches = Table(
    "code_rule_switches",
    metadata,
    Column("rule", _vocabulary(CodeRule, "code_rule"), primary_key=True),
    Column("is_off", Boolean, nullable=False),
    Column("is_alerted", Boolean, nullable=False),  # this count's one alert went
    # Answers before this aren't counted: the operator switched it back on then. None: all.
    Column("counted_from", DateTime(timezone=True), nullable=True),
    Column("changed_at", DateTime(timezone=True), nullable=False),
    Column("changed_by", _vocabulary(SwitchedBy, "switched_by"), nullable=False),
    Column("answers", Integer, nullable=False),
    Column("failed_checks", Integer, nullable=False),
    Column("thumbs_down", Integer, nullable=False),
    Column("people", Integer, nullable=False),
    CheckConstraint(
        f"NOT is_off OR rule NOT IN ({', '.join(repr(str(rule)) for rule in sorted(GUARD_RAILS))})",
        name="guard_rails_stay_on",
    ),
)

deletions = Table(
    "deletions",
    metadata,
    Column("deletion_id", Uuid, primary_key=True),
    Column("owner_kind", _vocabulary(OwnerKind, "owner_kind"), nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column("deleted_at", DateTime(timezone=True), nullable=False),
    *_bookkeeping_columns(),
)

# One row per half of each price fetch (D53): which source served it, whether the backup
# was needed, or that both failed. Nothing about any person: the ingest loads it for the
# freshness mart (slice A5), and the next fetch reads it to alert only once per failure.
price_fetches = Table(
    "price_fetches",
    metadata,
    Column("fetch_id", Uuid, primary_key=True),
    Column("price_group", _vocabulary(PriceGroup, "price_group"), nullable=False),
    Column("source", _vocabulary(PriceSource, "price_fetch_source"), nullable=True),
    Column("used_backup", Boolean, nullable=False),
    Column("worked", Boolean, nullable=False),
    Column("fetched_at", DateTime(timezone=True), nullable=False),
    *_bookkeeping_columns(),
)
Index("price_fetches_latest", price_fetches.c.price_group, price_fetches.c.fetched_at)

# The ingest reads each table in (updated_at, key) order, page by page.
for table in (requests, steps, feedback, deletions, price_fetches):
    key_column = next(iter(table.primary_key.columns))
    Index(f"{table.name}_updated_at_key", table.c.updated_at, key_column)
Index("steps_request_id", steps.c.request_id)
Index("grades_request_id", grades.c.request_id)
Index("requests_user_id", requests.c.user_id)
Index("requests_business_id", requests.c.business_id)
# The run history's pages, newest first, at any age (migration 0062, D101).
Index("requests_started_at", requests.c.started_at, requests.c.request_id)
Index("deletions_owner", deletions.c.owner_kind, deletions.c.owner_id)  # migration 0043
