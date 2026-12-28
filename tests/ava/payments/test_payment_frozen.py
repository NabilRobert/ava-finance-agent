"""A frozen or a leaving person's payments (D102): they can look and cancel, not go on; what
the admin already approved still counts, since it was paid."""

from datetime import UTC, datetime

from ava.deletion.owners import request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.people.freezing import freeze_person

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    send_code,
    send_proof,
)


async def _freeze(databases: Databases, payer: Payer) -> None:
    async with databases.app.begin() as connection:
        assert await freeze_person(connection, payer.user_id, "asked", datetime.now(UTC))


async def test_a_frozen_person_can_look_and_cancel_but_not_pay(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        await post_sign_up(client, payer)
        await _freeze(databases, payer)
        proof = await send_proof(client, payer)
        code = await send_code(client, payer, "12345")
        looked = await client.get(payer.path, headers=headers())
        cancelled = await client.delete(payer.path, headers=headers())
        again = await post_sign_up(client, payer)
    assert [each.json().get("reason") for each in (proof, code, again)] == ["frozen"] * 3
    assert (looked.status_code, cancelled.status_code) == (200, 200)


async def test_the_admin_can_approve_a_frozen_persons_payment(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        await _freeze(databases, payer)
        response = await decide(client, request_id, "approve")
    assert response.json()["request"]["state"] == "approved"


async def test_nothing_happens_to_the_payment_of_someone_leaving(databases: Databases) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        request_id = (await post_sign_up(client, payer)).json()["request_id"]
        await send_proof(client, payer)
        async with databases.app.begin() as connection:
            owner = Owner(kind=OwnerKind.USER, owner_id=payer.user_id)
            await request_deletion(connection, owner, datetime.now(UTC))
        looked = await client.get(payer.path, headers=headers())
        approved = await decide(client, request_id, "approve")
    assert (looked.status_code, approved.status_code) == (404, 404)
