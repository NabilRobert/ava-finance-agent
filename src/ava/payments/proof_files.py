"""Where proof files live, and how they go (D133).

They have a folder of their own inside the files folder, so the nightly backup takes them
with the receipts, while nothing that lists receipts sees them. Each is sealed with its
person's data key and bound to its proof id, as receipts are (entries/file_store.py).

`ava purge` runs `purge_proofs` daily. It deletes proofs a year after the decision, and any
file with no row. That second part is what makes a crash safe: a file is written just
before its row commits, so a crash in between leaves a sealed file no route can reach, and
the next purge removes it. It also finishes a deletion whose file couldn't be removed.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.payment_tables import payment_proofs, payment_requests
from ava.entries.file_store import SUFFIX, FileStore
from ava.payments.vocabulary import RequestState

log = logging.getLogger(__name__)
PROOFS_FOLDER: Final = "payment-proofs"
# How long a proof is kept after its request was decided. To be confirmed before launch.
PROOF_RETENTION: Final = timedelta(days=365)
# A file younger than this may belong to an upload whose row isn't committed yet.
UNCLAIMED_AFTER: Final = timedelta(hours=1)
# Still waiting for a decision, whatever an earlier rejection's date says.
UNDECIDED: Final = (RequestState.WAITING_PAYMENT, RequestState.PROOF_SENT)


def proof_store(files: FileStore) -> FileStore:
    """The proofs' own folder, given the folder every sealed file lives under."""
    return FileStore(files.root / PROOFS_FOLDER)


async def proof_ids_of(connection: AsyncConnection, user_id: uuid.UUID) -> list[uuid.UUID]:
    """A person's proofs. Read before their rows go: the rows cascade with the person."""
    found = await connection.scalars(
        select(payment_proofs.c.proof_id)
        .join(payment_requests, payment_requests.c.request_id == payment_proofs.c.request_id)
        .where(payment_requests.c.user_id == user_id)
    )
    return list(found.all())


async def purge_proofs(owner_engine: AsyncEngine, files: FileStore, now: datetime) -> int:
    """Deletes proofs past their year, then every file no row claims; how many files went."""
    old = select(payment_requests.c.request_id).where(
        payment_requests.c.decided_at < now - PROOF_RETENTION,
        payment_requests.c.state.not_in(UNDECIDED),
    )
    async with owner_engine.begin() as connection:
        await connection.execute(delete(payment_proofs).where(payment_proofs.c.request_id.in_(old)))
    # Files first, rows second: a proof saved in between has its row, and is young anyway.
    store = proof_store(files)
    settled = await asyncio.to_thread(_files_past, store.root, UNCLAIMED_AFTER)
    async with owner_engine.connect() as connection:
        claimed = set((await connection.scalars(select(payment_proofs.c.proof_id))).all())
    kept = {store.path_for(proof_id) for proof_id in claimed}
    return await asyncio.to_thread(_remove, [path for path in settled if path not in kept])


def _files_past(root: Path, age: timedelta) -> list[Path]:
    """The folder's files last written over `age` ago, half-written ones included."""
    newest = time.time() - age.total_seconds()
    return [path for path in root.glob(f"*/*{SUFFIX}*") if path.stat().st_mtime < newest]


def _remove(paths: Iterable[Path]) -> int:
    removed = 0
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as error:  # one file mustn't stop the rest; tomorrow's run tries again
            log.warning("a proof file stayed on disk: %s", type(error).__name__)
            continue
        removed += 1
    return removed
