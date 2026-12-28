"""Adding a notice to one person's bell (D142): the one function other parts call.

Call it inside the transaction that makes the thing happen (an approval, a reminder), so the
notice and its cause are kept or lost together. Give a `once_key` whenever the same call
could run twice (a retried job, a restart halfway through a run): the second call then adds
nothing, so a person never sees one thing twice.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.kinds import NoticeKind, NoticeValues
from ava.content.bell_tables import MAX_ONCE_KEY_CHARS, person_notices


async def add_notice(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    kind: NoticeKind,
    values: NoticeValues,
    once_key: str | None = None,
) -> uuid.UUID | None:
    """Adds the notice, unread; its id, or None when this person already has one with the
    same `once_key`. `once_key` None: no guard, each call adds one."""
    if once_key is not None and not 0 < len(once_key) <= MAX_ONCE_KEY_CHARS:
        raise ValueError(f"once_key must be 1 to {MAX_ONCE_KEY_CHARS} characters")
    notice_id = uuid.uuid4()
    added = await connection.execute(
        insert(person_notices)
        .values(
            notice_id=notice_id,
            user_id=user_id,
            kind=kind.value,
            notice_values=dict(values),
            once_key=once_key,
            created_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(
            index_elements=["user_id", "once_key"],
            index_where=person_notices.c.once_key.is_not(None),
        )
        .returning(person_notices.c.notice_id)
    )
    return added.scalar_one_or_none()
