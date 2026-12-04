"""Attaching a file through the API: gates G1-G5, idempotency, encryption, metadata."""

import base64
import uuid

import pytest
from sqlalchemy import Table, func, select, text
from sqlalchemy.exc import DBAPIError

from ava.content.tables import attachments, owner_keys
from ava.crypto import Sealed, open_sealed, unwrap_data_key
from ava.metadata.tables import requests, steps
from tests.ava_client import MASTER_KEY, add_person, attach_form, ava_client, headers, jpeg
from tests.conftest import Databases


async def _post(
    databases: Databases, form: dict[str, str], request_headers: dict[str, str]
) -> tuple[int, dict[str, str]]:
    async with ava_client(databases.app) as client:
        response = await client.post(
            "/v1/attachments",
            data=form,
            files={"file": ("receipt.jpg", jpeg(), "image/jpeg")},
            headers=request_headers,
        )
    return response.status_code, response.json()


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


async def test_an_attached_photo_is_stored_encrypted_and_recorded(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    status, body = await _post(databases, attach_form(user_id), headers())
    assert (status, body["status"]) == (200, "attached")
    async with databases.owner.connect() as connection:
        stored = (await connection.execute(select(attachments))).mappings().one()
        recorded = (await connection.execute(select(requests.c.status, requests.c.kind))).one()
        step_kinds = set((await connection.scalars(select(steps.c.step_kind))).all())
    assert stored["media_type"] == "image/webp"
    assert b"WEBP" not in stored["ciphertext"]  # encrypted, not the plain file
    assert tuple(recorded) == ("succeeded", "attach")
    assert {"gate", "check_file", "shrink", "encrypt", "store"} <= {
        str(kind) for kind in step_kinds
    }


async def test_the_stored_file_opens_with_the_owner_key_and_its_own_id(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _post(databases, attach_form(user_id), headers())
    async with databases.owner.connect() as connection:
        stored = (await connection.execute(select(attachments))).mappings().one()
        wrapped = await connection.scalar(select(owner_keys.c.wrapped_key))
    assert wrapped is not None
    data_key = unwrap_data_key(base64.b64decode(MASTER_KEY), wrapped)
    sealed = Sealed(stored["nonce"], stored["ciphertext"])
    assert open_sealed(data_key, sealed, stored["attachment_id"].bytes)[:4] == b"RIFF"


@pytest.mark.parametrize(
    ("case", "status", "reason"),
    [
        ("no caller key", 401, "missing_key"),
        ("no amount", 422, "missing_transaction_fields"),
        ("unknown user", 404, "unknown_user"),
        ("not a member", 403, "not_a_member"),
    ],
)
async def test_each_gate_refuses_and_records_its_reason(
    databases: Databases, case: str, status: int, reason: str
) -> None:
    user_id = await add_person(databases.app)
    form, request_headers = attach_form(user_id), headers()
    if case == "no caller key":
        request_headers = headers(caller_key=None)
    elif case == "no amount":
        form = attach_form(user_id, amount_minor=None)
    elif case == "unknown user":
        form = attach_form(uuid.uuid4())
    else:
        form = attach_form(user_id, business_id=uuid.uuid4())
    got_status, body = await _post(databases, form, request_headers)
    assert (got_status, body["reason"]) == (status, reason)
    async with databases.owner.connect() as connection:
        recorded = (
            await connection.execute(select(requests.c.status, requests.c.refusal_reason))
        ).one()
    assert tuple(recorded) == ("refused", reason)
    assert await _count(databases, attachments) == 0


async def test_a_repeated_idempotency_key_returns_the_first_result_once(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    form, request_headers = attach_form(user_id), headers("same-key")
    _, first = await _post(databases, form, request_headers)
    _, second = await _post(databases, form, request_headers)
    assert first == second
    assert await _count(databases, attachments) == 1


async def test_a_refused_request_does_not_use_up_its_key(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _post(databases, attach_form(user_id, amount_minor=None), headers("retry-key"))
    status, body = await _post(databases, attach_form(user_id), headers("retry-key"))
    assert (status, body["status"]) == (200, "attached")


async def test_a_member_attaches_for_the_business(databases: Databases) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id=business_id)
    status, _ = await _post(databases, attach_form(user_id, business_id=business_id), headers())
    async with databases.owner.connect() as connection:
        owner = (
            await connection.execute(select(attachments.c.owner_kind, attachments.c.owner_id))
        ).one()
    assert status == 200
    assert tuple(owner) == ("business", business_id)


async def test_the_pipeline_login_cannot_read_files(databases: Databases) -> None:
    async with databases.pipeline.connect() as connection:
        with pytest.raises(DBAPIError, match="permission denied"):
            await connection.execute(text("SELECT * FROM attachments"))
