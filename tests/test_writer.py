"""Ava's metadata writer: validation, upserts, deletion, and who may write."""

import uuid
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from ava.metadata.records import Owner
from ava.metadata.tables import deletions, requests, steps
from ava.metadata.vocabulary import OwnerKind, RefusalReason, RequestKind, RequestStatus
from ava.metadata.writer import delete_owner_metadata, record_requests, record_steps
from tests.conftest import Databases
from tests.support.factories import T0, request, step


def test_a_refused_request_without_a_reason_is_rejected() -> None:
    with pytest.raises(ValidationError, match="refusal reason"):
        request(status=RequestStatus.REFUSED)


def test_a_reason_on_a_request_that_was_not_refused_is_rejected() -> None:
    record = request()
    with pytest.raises(ValidationError, match="refusal reason"):
        record.model_validate({**record.model_dump(), "refusal_reason": RefusalReason.OVERLOADED})


def test_a_document_type_on_a_question_is_rejected() -> None:
    record = request()
    assert record.kind == RequestKind.ASK
    with pytest.raises(ValidationError, match="document type"):
        record.model_validate({**record.model_dump(), "document_type": "receipt"})


async def test_writing_a_request_again_updates_its_status(databases: Databases) -> None:
    started = request(status=RequestStatus.RUNNING)
    finished = started.model_copy(
        update={
            "status": RequestStatus.SUCCEEDED,
            "finished_at": T0,
            "updated_at": T0 + timedelta(seconds=2),
        }
    )
    async with databases.app.begin() as connection:
        await record_requests(connection, [started])
        await record_requests(connection, [finished])
        status = await connection.scalar(select(requests.c.status))
    assert status == RequestStatus.SUCCEEDED


async def test_deleting_a_user_removes_personal_rows_and_unlinks_business_rows(
    databases: Databases,
) -> None:
    user_id, business_id = uuid.uuid4(), uuid.uuid4()
    personal = request(user_id=user_id)
    for_business = request(at=T0 + timedelta(seconds=5), user_id=user_id, business_id=business_id)
    async with databases.app.begin() as connection:
        await record_requests(connection, [personal, for_business])
        await record_steps(connection, [step(personal), step(for_business)])
        await delete_owner_metadata(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), T0)
    async with databases.owner.connect() as connection:
        remaining = (await connection.execute(select(requests))).mappings().all()
        step_count = await connection.scalar(select(func.count()).select_from(steps))
        deletion_count = await connection.scalar(select(func.count()).select_from(deletions))
    assert [(row["request_id"], row["user_id"]) for row in remaining] == [
        (for_business.request_id, None)
    ]
    assert step_count == 1
    assert deletion_count == 1


async def test_unlinking_never_moves_updated_at_backwards(databases: Databases) -> None:
    user_id = uuid.uuid4()
    late = request(at=T0 + timedelta(hours=1), user_id=user_id, business_id=uuid.uuid4())
    async with databases.app.begin() as connection:
        await record_requests(connection, [late])
        await delete_owner_metadata(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), T0)
        updated_at = await connection.scalar(select(requests.c.updated_at))
    assert updated_at is not None
    assert updated_at > late.updated_at


async def test_the_pipeline_login_cannot_write(databases: Databases) -> None:
    async with databases.pipeline.connect() as connection:
        with pytest.raises(DBAPIError, match="permission denied"):
            await connection.execute(text("DELETE FROM requests"))
