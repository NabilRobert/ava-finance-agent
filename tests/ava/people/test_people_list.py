"""The people the admin approved (src/ava/people/people_list.py): everyone approved, the newest
agreement version each accepted, and a name for the admin looking and for people on v5,
whose privacy notice says the operator sees it (D48)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import update

from ava.agreement import CURRENT_VERSION, NAMES_SHOWN_FROM_VERSION, REQUIRED_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel

from ...conftest import Databases
from ...support.ava_client import add_person, admin_headers, ava_client


async def _named(databases: Databases, name: str, version: int | None) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(display_name=name)
        )
        if version is not None:
            await record_acceptance(
                connection, user_id, version, AgreementChannel.WEB, datetime.now(UTC)
            )
    return user_id


async def test_the_admin_sees_everyone_approved_with_names_only_their_own(
    databases: Databases,
) -> None:
    admin = await _named(databases, "Arthur Admin", CURRENT_VERSION)
    someone = await _named(databases, "Someone Else", 2)
    newcomer = await _named(databases, "Not Yet", None)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == newcomer).values(approval_status="pending")
        )
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/admin/people", params={"viewer_user_id": str(admin)}, headers=admin_headers()
        )
    body = response.json()
    by_id = {person["user_id"]: person for person in body["people"]}
    assert set(by_id) == {str(admin), str(someone)}  # not the one still waiting
    assert by_id[str(admin)]["display_name"] == "Arthur Admin"
    assert by_id[str(someone)]["display_name"] is None
    assert by_id[str(someone)]["agreement_version"] == 2
    assert "Someone Else" not in response.text


async def test_the_list_carries_the_version_people_must_have_accepted(
    databases: Databases,
) -> None:
    """Not the newest: a later correction needs no fresh acceptance, so nobody owes it (bug 117)."""
    async with ava_client(databases.app) as client:
        response = await client.get("/v1/admin/people", headers=admin_headers())
    assert response.json()["required_version"] == REQUIRED_VERSION


async def test_only_the_admin_can_list_people(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get("/v1/admin/people", headers=admin_headers(admin_key=None))
    assert response.status_code in (401, 403)


async def test_names_show_from_the_agreement_that_says_so(databases: Databases) -> None:
    admin = await _named(databases, "Arthur Admin", CURRENT_VERSION)
    on_v4 = await _named(databases, "Still Four", NAMES_SHOWN_FROM_VERSION - 1)
    on_v5 = await _named(databases, "Now Five", NAMES_SHOWN_FROM_VERSION)
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/admin/people", params={"viewer_user_id": str(admin)}, headers=admin_headers()
        )
    by_id = {person["user_id"]: person for person in response.json()["people"]}
    assert by_id[str(on_v5)]["display_name"] == "Now Five"
    assert by_id[str(on_v4)]["display_name"] is None
    assert "Still Four" not in response.text
