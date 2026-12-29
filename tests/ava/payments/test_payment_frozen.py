"""A frozen or a leaving person's payments (D102): they can look and cancel, not go on; what
the admin already approved still counts, since it was paid."""

import asyncio
from datetime import UTC, datetime

from ava.deletion.owners import request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.payments.contact_number import has_number_held, number_of, remove_number
from ava.people.freezing import freeze_person

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    FAKE_CONTACT,
    STARTS_ON,
    Payer,
    add_payer,
    decide,
    paying_ava,
    post_sign_up,
    send_code,
    send_proof,
    set_contact_number,
)

TYPED, CHANGED = "0812-0000-0002", "+6281200000002"  # made up
LOCK_WAIT_SECONDS = 0.3  # long enough to finish, had it not waited


async def _freeze(databases: Databases, payer: Payer) -> None:
    async with databases.app.begin() as connection:
        assert await freeze_person(connection, payer.user_id, "asked", datetime.now(UTC))


async def _number(databases: Databases, payer: Payer) -> str | None:
    """None: they have none."""
    async with databases.app.connect() as connection:
        return await number_of(connection, payer.user_id)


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


async def test_a_frozen_person_can_change_their_number_and_then_remove_it(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    await _freeze(databases, payer)
    path, body = f"/v1/people/{payer.user_id}/contact-number", {"number": TYPED}
    async with paying_ava(databases) as client:
        changed = await client.put(path, json=body, headers=headers())
        assert changed.json() == {"number": CHANGED, "problem": None}
        assert await _number(databases, payer) == CHANGED
        removed = await client.delete(path, headers=headers())
        assert removed.json() == {"number": None, "problem": None}
        back = await client.put(path, json=body, headers=headers())  # a first one again
    assert (back.status_code, back.json()["reason"]) == (403, "frozen")
    assert await _number(databases, payer) is None


async def test_a_frozen_person_cannot_give_a_first_number(databases: Databases) -> None:
    payer = await add_payer(databases)
    await set_contact_number(databases, payer.user_id, None)
    await _freeze(databases, payer)
    path = f"/v1/people/{payer.user_id}/contact-number"
    async with paying_ava(databases) as client:
        given = await client.put(path, json={"number": TYPED}, headers=headers())
    assert (given.status_code, given.json()["reason"]) == (403, "frozen")
    assert await _number(databases, payer) is None


async def test_a_change_waits_for_a_removal_going_on_and_finds_no_number(
    databases: Databases,
) -> None:
    payer = await add_payer(databases)
    assert await _number(databases, payer) == FAKE_CONTACT

    async def is_held() -> bool:
        async with databases.app.begin() as connection:
            return await has_number_held(connection, payer.user_id)

    async with databases.app.begin() as connection:
        assert await remove_number(connection, payer.user_id, datetime.now(UTC), STARTS_ON)
        changing = asyncio.create_task(is_held())
        done, _ = await asyncio.wait({changing}, timeout=LOCK_WAIT_SECONDS)
        assert not done  # the removal isn't saved yet, so it can't know
    assert await changing is False
