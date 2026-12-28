"""How much room one person's proofs may take on the server's disk in 24 hours (D133):
over all their requests, so signing up and cancelling again and again can't fill it."""

import asyncio
import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ava.content.payment_tables import payment_proofs
from ava.entries.file_store import FileStore
from ava.metadata.vocabulary import RefusalReason
from ava.payments.proof_files import proof_store
from ava.payments.proofs import ProofKeeper, add_proof
from ava.payments.requests import PROOF_BYTES_PER_DAY, cancel
from ava.request.gates import Admission, RefusedError

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY
from ...support.payments import Payer, add_payer, paying_ava, post_sign_up, send_proof, signed_up

NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # in Jakarta
PDF = b"%PDF-1.7 made up"
OTHER_PDF = b"%PDF-1.7 another"  # as long as PDF
ROOM_FOR_ONE = PROOF_BYTES_PER_DAY - len(PDF)  # already kept, so exactly one more PDF fits


async def _sent_and_cancelled(
    databases: Databases, payer: Payer, sent_at: datetime, size_bytes: int
) -> None:
    """An earlier request of theirs with a proof of that size, cancelled since."""
    request = await signed_up(databases, payer, sent_at)
    async with databases.app.begin() as connection:
        await connection.execute(
            payment_proofs.insert().values(
                proof_id=request.request_id,
                request_id=request.request_id,
                media_type="application/pdf",
                size_bytes=size_bytes,
                sent_hash="0" * 64,
                created_at=sent_at,
            )
        )
        await cancel(connection, payer.user_id, sent_at)


async def _send(databases: Databases, payer: Payer, folder: Path, content: bytes = PDF) -> str:
    """Sends a proof at noon: "kept", or the refusal's reason."""
    keeper = ProofKeeper(proof_store(FileStore(folder)), base64.b64decode(MASTER_KEY))
    admission = Admission(None, None, payer.user_id, None)
    try:
        await add_proof(databases.app, admission, content, keeper, NOON)
    except RefusedError as refused:
        return refused.reason
    return "kept"


@pytest.mark.parametrize(
    ("hours_ago", "size_bytes", "answer"),
    [
        (1, ROOM_FOR_ONE, "kept"),
        (1, ROOM_FOR_ONE + 1, RefusalReason.RATE_LIMITED),
        (24, PROOF_BYTES_PER_DAY, RefusalReason.RATE_LIMITED),
        (24.01, PROOF_BYTES_PER_DAY, "kept"),
    ],
)
async def test_cancelled_requests_count_toward_the_last_24_hours(
    databases: Databases, tmp_path: Path, hours_ago: float, size_bytes: int, answer: str
) -> None:
    payer = await add_payer(databases)
    await _sent_and_cancelled(databases, payer, NOON - timedelta(hours=hours_ago), size_bytes)
    await signed_up(databases, payer, NOON)
    assert await _send(databases, payer, tmp_path) == answer


async def test_someone_elses_proofs_take_none_of_the_room(
    databases: Databases, tmp_path: Path
) -> None:
    payer, other = await add_payer(databases), await add_payer(databases)
    await _sent_and_cancelled(databases, other, NOON, PROOF_BYTES_PER_DAY)
    await signed_up(databases, payer, NOON)
    assert await _send(databases, payer, tmp_path) == "kept"


async def test_two_proofs_at_once_dont_share_the_last_room(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await add_payer(databases)
    await _sent_and_cancelled(databases, payer, NOON, ROOM_FOR_ONE)
    await signed_up(databases, payer, NOON)
    answers = await asyncio.gather(
        _send(databases, payer, tmp_path), _send(databases, payer, tmp_path, OTHER_PDF)
    )
    assert sorted(answers) == ["kept", RefusalReason.RATE_LIMITED]


async def test_past_the_room_the_route_says_rate_limited_and_keeps_no_file(
    databases: Databases, tmp_path: Path
) -> None:
    payer = await add_payer(databases)
    await _sent_and_cancelled(databases, payer, datetime.now(UTC), PROOF_BYTES_PER_DAY)
    async with paying_ava(databases, files_dir=tmp_path) as client:
        await post_sign_up(client, payer)
        response = await send_proof(client, payer, PDF)
    assert (response.status_code, response.json()["reason"]) == (429, "rate_limited")
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []
