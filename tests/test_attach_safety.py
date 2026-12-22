"""An attach can't touch an entry that isn't the caller's, and an entry it adds passes the
same checks as any other: amounts in range, names within their column, the entry limit."""

import uuid
from dataclasses import replace
from datetime import date

import httpx

from ava.content.tables import ledger_entries
from ava.rate_limits import PersonLimits
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, attach_form, ava_client, headers, jpeg
from tests.support.scripted_model import scripted_model, services_with

CALLER = {"X-Caller-Key": CALLER_KEY}
UNPROCESSABLE = 422


async def _entry(databases: Databases, **owner: uuid.UUID) -> uuid.UUID:
    """A saved entry; `owner` is user_id=… or business_id=…."""
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                transaction_name="sewa",
                amount_minor=1_000_000,
                currency="IDR",
                occurred_on=date(2026, 12, 1),
                **owner,
            )
        )
    return entry_id


async def _attach(
    client: httpx.AsyncClient, user_id: uuid.UUID, **changes: object
) -> httpx.Response:
    files = {"file": ("r.jpg", jpeg(64, 64), "image/jpeg")}
    return await client.post(
        "/v1/attachments", data=attach_form(user_id, **changes), files=files, headers=headers()
    )


async def test_attaching_to_someone_elses_entry_is_refused_and_they_can_still_delete_it(
    databases: Databases,
) -> None:
    owner, stranger = await add_person(databases.app), await add_person(databases.app)
    entry_id = await _entry(databases, user_id=owner)
    async with ava_client(databases.app) as client:
        attached = await _attach(client, stranger, entry_id=entry_id)
        deleted = await client.delete(
            f"/v1/entries/{entry_id}", params={"user_id": str(owner)}, headers=CALLER
        )
    assert (attached.status_code, attached.json()["reason"]) == (404, "entry_not_found")
    assert deleted.status_code == 200


async def test_a_member_cant_attach_to_a_business_entry_from_personal_scope(
    databases: Databases,
) -> None:
    business_id = uuid.uuid4()
    member = await add_person(databases.app, business_id=business_id)
    entry_id = await _entry(databases, business_id=business_id)
    async with ava_client(databases.app) as client:
        personal = await _attach(client, member, entry_id=entry_id)
        in_business = await _attach(client, member, entry_id=entry_id, business_id=business_id)
    assert personal.json()["reason"] == "entry_not_found"
    assert in_business.json()["status"] == "attached"


async def test_an_attachs_amount_and_name_are_checked_like_any_entry(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        responses = [
            await _attach(client, me, amount_minor=-5_000_000),
            await _attach(client, me, amount_minor=10**19),
            await _attach(client, me, amount_minor=10_000_001, currency="JPY"),
            await _attach(client, me, transaction_name="x" * 201),
            await _attach(client, me, transaction_name="   "),
        ]
        listed = await client.get("/v1/entries", params={"user_id": str(me)}, headers=CALLER)
    assert [response.status_code for response in responses] == [UNPROCESSABLE] * len(responses)
    assert listed.json()["entries"] == []


async def test_an_attach_that_adds_an_entry_counts_against_the_entry_limit(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    services = services_with(scripted_model(None, lambda _results: "Halo."))
    strict = replace(services, limits=PersonLimits(entries=1))
    async with ava_client(databases.app, strict) as client:
        first = await _attach(client, me)
        second = await _attach(client, me)
    assert first.json()["status"] == "attached"
    assert (second.status_code, second.json()["reason"]) == (429, "rate_limited")


async def test_a_second_file_on_ones_own_entry_doesnt_count_as_a_new_entry(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    entry_id = await _entry(databases, user_id=me)
    services = services_with(scripted_model(None, lambda _results: "Halo."))
    strict = replace(services, limits=PersonLimits(entries=1))
    async with ava_client(databases.app, strict) as client:
        responses = [await _attach(client, me, entry_id=entry_id) for _ in range(3)]
    assert [response.json()["status"] for response in responses] == ["attached"] * 3
