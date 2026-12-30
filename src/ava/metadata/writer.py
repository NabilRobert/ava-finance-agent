"""The only code that writes Ava's metadata tables (one writer per table).

Requests are upserted: Ava writes a request when it starts and again when it
finishes, and the second write must move `updated_at` forward so the ingest
sees the change (phase 4, "Late updates").
"""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import delete, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ids import uuid7
from ava.metadata.code_rules import CodeRule
from ava.metadata.records import (
    FeedbackRecord,
    GradeRecord,
    Owner,
    RequestRecord,
    StepRecord,
    as_row,
)
from ava.metadata.tables import (
    SCHEMA_VERSION,
    deletions,
    feedback,
    grades,
    request_channels,
    request_routes,
    requests,
    steps,
)
from ava.metadata.vocabulary import ChatChannel, OwnerKind, Route

ONE_MICROSECOND = timedelta(microseconds=1)

# Columns a later write of the same request may change; the rest are fixed at start.
REQUEST_COLUMNS_THAT_CHANGE = ("status", "refusal_reason", "cache_hit", "finished_at", "updated_at")


def _rows(
    records: Sequence[RequestRecord | StepRecord | FeedbackRecord | GradeRecord],
) -> list[dict[str, object]]:
    """Rows for an executemany: SQLAlchemy batches them under asyncpg's parameter limit."""
    return [as_row(record, SCHEMA_VERSION) for record in records]


async def record_requests(connection: AsyncConnection, records: Sequence[RequestRecord]) -> None:
    if not records:
        return
    statement = insert(requests)
    statement = statement.on_conflict_do_update(
        index_elements=[requests.c.request_id],
        set_={name: statement.excluded[name] for name in REQUEST_COLUMNS_THAT_CHANGE},
    )
    await connection.execute(statement, _rows(records))


async def record_channel(
    connection: AsyncConnection, request_id: uuid.UUID, channel: ChatChannel
) -> None:
    """Where a request came in. Fixed at its start: a later write of the request keeps it."""
    statement = insert(request_channels).values(request_id=request_id, channel=channel)
    await connection.execute(statement.on_conflict_do_nothing(index_elements=["request_id"]))


async def record_route(
    connection: AsyncConnection, request_id: uuid.UUID, route: Route, rule: CodeRule | None = None
) -> None:
    """Which path Ask's router took for this question (D112), and the code rule that answered
    it (D157); None: the model, or a limit's refusal."""
    await connection.execute(
        insert(request_routes).values(request_id=request_id, route=route, rule=rule)
    )


async def record_steps(connection: AsyncConnection, records: Sequence[StepRecord]) -> None:
    if not records:
        return
    await connection.execute(insert(steps), _rows(records))


async def record_grades(connection: AsyncConnection, records: Sequence[GradeRecord]) -> None:
    if not records:
        return
    await connection.execute(insert(grades), _rows(records))


async def record_feedback(connection: AsyncConnection, records: Sequence[FeedbackRecord]) -> None:
    """A later thumb replaces an earlier one for the same answer."""
    if not records:
        return
    statement = insert(feedback)
    statement = statement.on_conflict_do_update(
        index_elements=[feedback.c.request_id],
        set_={"rating": statement.excluded.rating, "updated_at": statement.excluded.updated_at},
    )
    await connection.execute(statement, _rows(records))


async def delete_owner_metadata(connection: AsyncConnection, owner: Owner, at: datetime) -> None:
    """Deletes an owner's metadata and records the deletion for the pipeline (A8).

    A person's personal requests go (their steps and feedback cascade). Business
    requests they made stay with the business, with the person's id removed.
    Deleting a business removes every request made in its name.
    """
    if owner.kind == OwnerKind.BUSINESS:
        await connection.execute(delete(requests).where(requests.c.business_id == owner.owner_id))
    else:
        personal = (requests.c.user_id == owner.owner_id) & requests.c.business_id.is_(None)
        await connection.execute(delete(requests).where(personal))
        # updated_at only moves forward, or the warehouse's "only if newer"
        # rule would ignore the change.
        await connection.execute(
            update(requests)
            .where(requests.c.user_id == owner.owner_id)
            .values(
                user_id=None, updated_at=func.greatest(requests.c.updated_at + ONE_MICROSECOND, at)
            )
        )
    await connection.execute(
        insert(deletions).values(
            deletion_id=uuid7(at),
            owner_kind=owner.kind,
            owner_id=owner.owner_id,
            deleted_at=at,
            schema_version=SCHEMA_VERSION,
            updated_at=at,
        )
    )
