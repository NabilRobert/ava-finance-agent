"""Room for receipts on the server's disk (D68): a daily quota per owner, and a floor of
free space that new receipts never go below.

Photos are shrunk before they're kept (about 80 KB each), but PDFs are kept as sent, and
with open sign-up nothing else stopped one account, or many, from filling the disk. A full
disk would stop Postgres too, and every other app on the shared server. So uploads stop
first: past the quota a person waits (refused as rate_limited), and below the floor
everyone does (refused as overloaded), while entries, questions and the database go on.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import attachments
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import RefusalReason
from ava.request.gates import RefusedError

log = logging.getLogger(__name__)

BYTES_PER_MB = 1024 * 1024
# About 600 shrunk photos or 25 of the largest PDFs: far past a person's real day.
RECEIPT_BYTES_PER_DAY = 50 * BYTES_PER_MB
QUOTA_WINDOW = timedelta(hours=24)  # rolling, so no time zone decides when it resets
# The server's own rule for builds and pulls (stop under 3 GB free): Postgres keeps room.
MIN_FREE_DISK_BYTES = 3 * 1024 * BYTES_PER_MB


def check_disk(files: FileStore) -> None:
    """Refuses every new receipt while the files' disk is short of space."""
    free = files.free_bytes()
    if free < MIN_FREE_DISK_BYTES:
        log.warning("receipts refused: %d MB free on the files disk", free // BYTES_PER_MB)
        raise RefusedError(RefusalReason.OVERLOADED)


async def check_quota(
    connection: AsyncConnection, owner: Owner, incoming_bytes: int, now: datetime
) -> None:
    """Refuses a receipt that would take the owner past today's quota. It reads the
    attachments_owner index (migration 0043), so the sum costs one index range."""
    kept = await connection.scalar(
        select(func.coalesce(func.sum(attachments.c.size_bytes), 0)).where(
            attachments.c.owner_kind == owner.kind,
            attachments.c.owner_id == owner.owner_id,
            attachments.c.created_at >= now - QUOTA_WINDOW,
        )
    )
    if (kept or 0) + incoming_bytes > RECEIPT_BYTES_PER_DAY:
        raise RefusedError(RefusalReason.RATE_LIMITED)
