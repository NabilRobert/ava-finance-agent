"""The admin's Pengumuman (D142): drafts reach nobody; publishing needs the preview's
version and keeps all or nothing, plans on or off; chats go to owed people only, one chat
each; the preview says who reads which language; take-down; admin only."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from ava.bell import publishing
from ava.content.bell_tables import announcements
from ava.content.tables import users
from ava.deletion.owners import request_deletion
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.payments.setup import PaymentsSetup

from ...conftest import Databases
from ...support.announcements import (
    ANNOUNCEMENTS,
    deliveries_of,
    draft,
    freeze,
    owed_person,
    published,
    written,
)
from ...support.ava_client import admin_headers, headers
from ...support.payments import add_payer, paying_ava


async def test_a_small_one_goes_to_the_bell_only(databases: Databases) -> None:
    admin, person = await owed_person(databases), await owed_person(databases)
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("small"))
        bell = (await ava.get(f"/v1/people/{person}/bell", headers=headers())).json()
    assert shown["state"] == "live"
    assert await deliveries_of(databases, shown["announcement_id"]) == {}
    assert [item["texts"]["id"]["title"] for item in bell["announcements"]] == ["Fitur baru"]
    assert bell["unread"] == 1


async def test_a_big_one_queues_one_chat_each_telegram_first(databases: Databases) -> None:
    admin = await owed_person(databases)
    on_whatsapp = await owed_person(databases, "whatsapp")
    on_neither = await owed_person(databases, "none")
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("big"))
    queued = await deliveries_of(databases, shown["announcement_id"])
    assert queued == {admin: "telegram", on_whatsapp: "whatsapp"}
    assert on_neither not in queued


async def test_someone_who_owes_a_newer_agreement_is_still_told(databases: Databases) -> None:
    admin = await owed_person(databases)
    on_an_old_version = await owed_person(databases, version=1)
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("big"))
    assert on_an_old_version in await deliveries_of(databases, shown["announcement_id"])


async def test_blocked_frozen_deleting_and_never_accepted_people_are_not_told(
    databases: Databases,
) -> None:
    admin = await owed_person(databases)
    blocked, frozen, deleting = [await owed_person(databases) for _ in range(3)]
    never_accepted = (await add_payer(databases)).user_id
    async with databases.owner.begin() as connection:
        declined = update(users).where(users.c.user_id == blocked)
        await connection.execute(declined.values(approval_status=ApprovalStatus.DECLINED))
    await freeze(databases, frozen)
    async with databases.app.begin() as connection:
        owner = Owner(kind=OwnerKind.USER, owner_id=deleting)
        await request_deletion(connection, owner, datetime.now(UTC))
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("big"))
    queued = await deliveries_of(databases, shown["announcement_id"])
    assert set(queued) == {admin}
    assert never_accepted not in queued


async def test_publish_refuses_a_draft_changed_since_the_preview(databases: Databases) -> None:
    admin = await owed_person(databases)
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("big"))
        path = f"{ANNOUNCEMENTS}/{made['announcement_id']}"
        await ava.put(path, json=written("big", english=True), headers=admin_headers())
        body = {"updated_at": made["updated_at"]}
        refused = await ava.post(f"{path}/publish", json=body, headers=admin_headers())
    assert (refused.status_code, refused.json()) == (409, {"reason": "changed"})
    assert await deliveries_of(databases, made["announcement_id"]) == {}


async def test_a_published_one_cant_be_published_changed_or_deleted(databases: Databases) -> None:
    admin = await owed_person(databases)
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("small"))
        path = f"{ANNOUNCEMENTS}/{shown['announcement_id']}"
        again = await ava.post(
            f"{path}/publish", json={"updated_at": shown["updated_at"]}, headers=admin_headers()
        )
        changed = await ava.put(path, json=written("small"), headers=admin_headers())
        deleted = await ava.delete(path, headers=admin_headers())
    assert [each.json()["reason"] for each in (again, changed, deleted)] == ["not_a_draft"] * 3


async def test_a_draft_can_be_deleted(databases: Databases) -> None:
    admin = await owed_person(databases)
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("small"))
        deleted = await ava.delete(
            f"{ANNOUNCEMENTS}/{made['announcement_id']}", headers=admin_headers()
        )
        listed = (await ava.get(ANNOUNCEMENTS, headers=admin_headers())).json()
    assert deleted.status_code == 204
    assert listed["items"] == []


async def test_publish_keeps_nothing_when_queueing_fails_halfway(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = await owed_person(databases)

    async def failing_queue(*_args: object) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(publishing, "_queue_chats", failing_queue)
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("big"))
        path = f"{ANNOUNCEMENTS}/{made['announcement_id']}/publish"
        with pytest.raises(RuntimeError):
            await ava.post(path, json={"updated_at": made["updated_at"]}, headers=admin_headers())
    async with databases.owner.begin() as connection:
        kept = await connection.scalar(
            select(announcements.c.published_at).where(
                announcements.c.announcement_id == uuid.UUID(made["announcement_id"])
            )
        )
    assert kept is None


async def test_the_launch_can_be_announced_before_plans_start(databases: Databases) -> None:
    admin, person = await owed_person(databases), await owed_person(databases)
    async with paying_ava(databases, setup=PaymentsSetup()) as ava:
        shown = await published(ava, admin, written("big"))
        bell = (await ava.get(f"/v1/people/{person}/bell", headers=headers())).json()
    assert shown["state"] == "live"
    assert person in await deliveries_of(databases, shown["announcement_id"])
    assert len(bell["announcements"]) == 1


async def test_maintenance_needs_an_end_and_the_others_refuse_one(databases: Databases) -> None:
    admin = await owed_person(databases)
    later = datetime.now(UTC) + timedelta(hours=2)
    async with paying_ava(databases) as ava:
        no_end = await ava.post(
            ANNOUNCEMENTS,
            json={**written("maintenance"), "admin_user_id": str(admin)},
            headers=admin_headers(),
        )
        small_with_end = await ava.post(
            ANNOUNCEMENTS,
            json={**written("small", ends_at=later), "admin_user_id": str(admin)},
            headers=admin_headers(),
        )
    assert no_end.json() == {"reason": "ends_at_required"}
    assert small_with_end.json() == {"reason": "ends_at_not_allowed"}


async def test_a_maintenance_one_past_its_end_cant_be_published(databases: Databases) -> None:
    admin = await owed_person(databases)
    soon = datetime.now(UTC) + timedelta(seconds=1)
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("maintenance", ends_at=soon))
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(announcements).values(ends_at=datetime.now(UTC) - timedelta(minutes=1))
            )
        path = f"{ANNOUNCEMENTS}/{made['announcement_id']}/publish"
        refused = await ava.post(
            path, json={"updated_at": made["updated_at"]}, headers=admin_headers()
        )
    assert (refused.status_code, refused.json()) == (422, {"reason": "ends_at_past"})


@pytest.mark.usefixtures("japanese_on")
async def test_the_preview_says_who_reads_which_language(databases: Databases) -> None:
    admin = await owed_person(databases)
    await owed_person(databases, "whatsapp", language="ja")
    await owed_person(databases, language="en")
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("big", english=True))
        preview = (
            await ava.get(
                f"{ANNOUNCEMENTS}/{made['announcement_id']}/preview", headers=admin_headers()
            )
        ).json()
    assert preview["reach"] == {"telegram": 2, "whatsapp": 1}
    assert preview["languages"] == [
        {"language": "en", "shown_in": "en", "people": 1},
        {"language": "id", "shown_in": "id", "people": 1},
        {"language": "ja", "shown_in": "en", "people": 1},
    ]


async def test_a_small_ones_preview_reaches_no_chat(databases: Databases) -> None:
    admin = await owed_person(databases)
    async with paying_ava(databases) as ava:
        made = await draft(ava, admin, written("small"))
        preview = (
            await ava.get(
                f"{ANNOUNCEMENTS}/{made['announcement_id']}/preview", headers=admin_headers()
            )
        ).json()
    assert preview["reach"] == {"telegram": 0, "whatsapp": 0}


async def test_taking_one_down_takes_it_out_of_the_bell(databases: Databases) -> None:
    admin = await owed_person(databases)
    async with paying_ava(databases) as ava:
        shown = await published(ava, admin, written("small"))
        path = f"{ANNOUNCEMENTS}/{shown['announcement_id']}/take-down"
        taken = await ava.post(path, headers=admin_headers())
        again = await ava.post(path, headers=admin_headers())
        bell = (await ava.get(f"/v1/people/{admin}/bell", headers=headers())).json()
    assert taken.json()["state"] == "taken_down"
    assert again.json() == {"reason": "not_live"}
    assert (bell["announcements"], bell["unread"]) == ([], 0)


async def test_the_routes_are_for_the_admin_only(databases: Databases) -> None:
    async with paying_ava(databases) as ava:
        listed = await ava.get(ANNOUNCEMENTS, headers=headers())
    assert listed.status_code in (401, 403)


async def test_a_title_is_one_line_within_its_limit(databases: Databases) -> None:
    admin = await owed_person(databases)
    two_lines = written("small")
    two_lines["texts"] = {"id": {"title": "Satu\nDua", "body": "Isi."}}
    too_long = written("small")
    too_long["texts"] = {"id": {"title": "x" * 81, "body": "Isi."}}
    async with paying_ava(databases) as ava:
        answers = [
            await ava.post(
                ANNOUNCEMENTS, json={**body, "admin_user_id": str(admin)}, headers=admin_headers()
            )
            for body in (two_lines, too_long)
        ]
    assert [answer.status_code for answer in answers] == [422, 422]
