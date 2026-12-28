"""Signing up in Yosan's WhatsApp chat, on Ava's side (D89): a "setuju" opens an approved
account with its WhatsApp and acceptance, once per chat, never onto a taken phone; the
admin's fixes and the changed-terms notice wait for the next reply; and no clean-up deletes
such a person."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import Table, func, select, update
from sqlalchemy.exc import DBAPIError

from ava.agreement import CURRENT_VERSION
from ava.agreement.chat_notice import TERMS_PATH, TOLD_VERSION, notice_text
from ava.content.agreement_tables import agreement_acceptances
from ava.content.fix_tables import entry_fixes
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.deletion.retention import purge_expired
from ava.whatsapp.terms import NOTICE_VERSION as TERMS_VERSION
from ava_client.whatsapp_notices import DueFixJson, WhatsAppNoticesJson

from ..conftest import Databases
from ..support.agreement_versions import REQUIRED_BEFORE_V11, asked_before_v11
from ..support.ava_client import admin_headers, ava_client, headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly, connected_person, ready_person

PHONE = "628111222333"


@pytest.fixture
async def ava(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_client(databases.app) as client:
        yield client


async def _sign_up(
    ava: httpx.AsyncClient, lid: str, phone: str | None = PHONE, version: int = CURRENT_VERSION
) -> httpx.Response:
    body = {
        "whatsapp_id": lid,
        "phone": phone,
        "accepted_version": version,
        "terms_version": TERMS_VERSION,
        "language": "id",
    }
    return await ava.post("/v1/whatsapp/sign-ups", json=body, headers=headers())


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(table)) or 0)


async def test_setuju_opens_an_approved_account_with_its_whatsapp(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    lid = new_lid()
    response = await _sign_up(ava, lid)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "joined"
    user_id = uuid.UUID(response.json()["user_id"])
    async with databases.owner.connect() as connection:
        person = (await connection.execute(select(users).where(users.c.user_id == user_id))).one()
        chat = (await connection.execute(select(whatsapp_accounts))).one()
        accepted = (await connection.execute(select(agreement_acceptances))).one()
    assert (person.approval_status, person.telegram_user_id, person.language) == (
        "approved",
        None,
        "id",
    )
    assert person.display_name is None  # WhatsApp's profile name is never read
    assert (chat.user_id, chat.whatsapp_id, chat.phone) == (user_id, lid, PHONE)
    assert (accepted.version, accepted.channel) == (CURRENT_VERSION, "whatsapp")


async def test_a_second_setuju_from_the_same_chat_makes_no_second_person(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    lid = new_lid()
    first = (await _sign_up(ava, lid)).json()
    again = (await _sign_up(ava, lid)).json()
    assert again == {"status": "known", "user_id": first["user_id"]}
    assert await _count(databases, users) == 1


async def test_two_setujus_at_once_one_without_the_phone_make_one_person(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    """They lock on the chat as well as the phone, so the second waits and finds the first
    rather than tripping on the chat's unique key."""
    lid = new_lid()
    answers = await asyncio.gather(_sign_up(ava, lid), _sign_up(ava, lid, phone=None))
    assert sorted(answer.json()["status"] for answer in answers) == ["joined", "known"]
    assert await _count(databases, users) == 1


async def test_a_connected_person_owing_the_agreement_accepts_it_in_the_chat(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    someone, lid = await ready_person(databases.app, has_accepted=False), new_lid()
    await connect_directly(databases.app, someone, lid)
    response = await _sign_up(ava, lid)
    assert response.json() == {"status": "known", "user_id": str(someone)}
    async with databases.owner.connect() as connection:
        accepted = (await connection.execute(select(agreement_acceptances))).one()
    assert (accepted.user_id, accepted.version, accepted.channel) == (
        someone,
        CURRENT_VERSION,
        "whatsapp",
    )


async def test_an_old_version_keeps_nothing(ava: httpx.AsyncClient, databases: Databases) -> None:
    response = await _sign_up(ava, new_lid(), version=CURRENT_VERSION - 1)
    assert response.status_code == 409
    assert await _count(databases, users) == 0


async def test_a_phone_already_on_an_account_is_sent_to_connect_instead(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    someone = await ready_person(databases.app)
    await connect_directly(databases.app, someone, new_lid(), phone=PHONE)
    response = await _sign_up(ava, new_lid())
    assert response.json() == {"status": "taken", "user_id": None}
    assert await _count(databases, users) == 1


async def _saved_entry(ava: httpx.AsyncClient, user_id: str) -> tuple[str, str]:
    body = {"user_id": user_id, "text": "kopi 25rb", "channel": "whatsapp"}
    draft = (await ava.post("/v1/entries/drafts", json=body, headers=headers())).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = (await ava.post(path, json={"user_id": user_id}, headers=headers())).json()
    return draft["request_id"], saved["entry_id"]


async def _fix_category(ava: httpx.AsyncClient, user_id: str) -> None:
    request_id, entry_id = await _saved_entry(ava, user_id)
    body = {"admin_user_id": str(uuid.uuid4()), "request_id": request_id, "category": "Hiburan"}
    response = await ava.patch(f"/v1/admin/entries/{entry_id}", json=body, headers=admin_headers())
    assert response.status_code == 200, response.text


async def _sent_notices(ava: httpx.AsyncClient, user_id: str) -> WhatsAppNoticesJson:
    """What a reply carried, marked told as the service does once it was sent."""
    path = f"/v1/people/{user_id}/whatsapp/notices"
    response = await ava.get(path, headers=headers())
    assert response.status_code == 200, response.text
    owed: WhatsAppNoticesJson = response.json()
    told = await ava.post(f"{path}/told", json=dict(owed["told"]), headers=headers())
    assert told.status_code == 204, told.text
    return owed


async def _notices(ava: httpx.AsyncClient, user_id: str) -> list[DueFixJson]:
    return (await _sent_notices(ava, user_id))["fixes"]


async def _terms_notice(ava: httpx.AsyncClient, user_id: str) -> str | None:
    return (await _sent_notices(ava, user_id))["terms_notice"]


async def test_a_fix_waits_for_the_whatsapp_only_persons_next_reply_once(
    ava: httpx.AsyncClient,
) -> None:
    user_id = (await _sign_up(ava, new_lid())).json()["user_id"]
    await _fix_category(ava, user_id)
    [fix] = await _notices(ava, user_id)
    assert str(fix["transaction_name"]).lower() == "kopi"
    assert fix["currency"] == "IDR"
    assert fix["changes"] == {"category": {"before": "Makan", "after": "Hiburan"}}
    assert await _notices(ava, user_id) == []  # told once


async def test_a_queued_terms_notice_comes_once_in_the_persons_language(
    ava: httpx.AsyncClient, databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Queued as `ava-bot tell-terms` queues it (D106); the text is Ava's whole message."""
    asked_before_v11(monkeypatch)
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(terms_notice_queued_version=TOLD_VERSION)
        )
        # Let in before v8: whoever accepted v8 has read it, so is owed nothing.
        await connection.execute(
            update(agreement_acceptances)
            .where(agreement_acceptances.c.user_id == user_id)
            .values(version=REQUIRED_BEFORE_V11)
        )
    notice = await _terms_notice(ava, str(user_id))
    assert isinstance(notice, str)
    link = notice.rsplit(" ", 1)[-1]
    assert link.endswith(TERMS_PATH)
    assert notice == notice_text("id", link.removesuffix(TERMS_PATH))  # ready_person's "id"
    assert await _terms_notice(ava, str(user_id)) is None  # told once


async def test_a_telegram_persons_fix_is_not_kept_for_whatsapp(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    someone = await ready_person(databases.app)
    await connect_directly(databases.app, someone, new_lid())
    await _fix_category(ava, str(someone))
    assert await _notices(ava, str(someone)) == []  # the web back end tells them on Telegram


async def test_no_clean_up_deletes_a_whatsapp_sign_up(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    """Bug 66's area: the purges look for a Telegram id or an email, and this person has
    neither. A month on, every purge has had its chance."""
    await _sign_up(ava, new_lid())
    await purge_expired(databases.owner, datetime.now(UTC) + timedelta(days=30))
    assert await _count(databases, users) == 1
    assert await _count(databases, whatsapp_accounts) == 1


async def test_ava_may_clear_the_mark_but_never_rewrite_a_fix(
    ava: httpx.AsyncClient, databases: Databases
) -> None:
    user_id = (await _sign_up(ava, new_lid())).json()["user_id"]
    await _fix_category(ava, user_id)
    async with databases.app.connect() as connection:
        with pytest.raises(DBAPIError, match="permission denied"):
            await connection.execute(update(entry_fixes).values(changes={}))
