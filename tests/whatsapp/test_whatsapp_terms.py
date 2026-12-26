"""WhatsApp's clauses as an opt-in notice (D90): accepted only by someone starting on
WhatsApp, recorded with its version, and nothing WhatsApp-specific kept before that."""

import uuid
from collections.abc import AsyncGenerator, Mapping
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import Row, select

from ava.agreement import CURRENT_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.asset_tables import feature_choices
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.whatsapp import confirm as whatsapp_confirm
from ava.whatsapp import signup as whatsapp_signup
from ava.whatsapp import terms as whatsapp_terms
from ava.whatsapp.terms import NOTICE_VERSION

from ..conftest import Databases
from ..support.ava_client import ava_client, headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly, ready_person

PHONE = "628111222333"
OTHER_PHONE = "628444555666"
YOSAN_NUMBER = "628000000001"


@pytest.fixture
async def ava(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", YOSAN_NUMBER)  # codes need WhatsApp on
    async with ava_client(databases.app) as client:
        yield client


async def _post(ava: httpx.AsyncClient, path: str, body: Mapping[str, object]) -> httpx.Response:
    return await ava.post(path, json=body, headers=headers())


async def _claimed(ava: httpx.AsyncClient, user_id: uuid.UUID, lid: str) -> None:
    code = (await _post(ava, f"/v1/people/{user_id}/whatsapp/codes", {})).json()["code"]
    claim = {"code": code, "whatsapp_id": lid, "phone": PHONE}
    assert (await _post(ava, "/v1/whatsapp/claims", claim)).json()["status"] == "ask"


async def _whatsapp_choices(databases: Databases) -> list[Row[*tuple[object, ...]]]:
    """Their whatsapp feature choices: every column, read by name."""
    async with databases.owner.connect() as connection:
        query = select(feature_choices).where(feature_choices.c.feature == "whatsapp")
        return list((await connection.execute(query)).all())


async def _phones(databases: Databases) -> list[str | None]:
    async with databases.owner.connect() as connection:
        return list((await connection.scalars(select(whatsapp_accounts.c.phone))).all())


async def test_a_claim_keeps_no_phone_and_ya_keeps_it_with_the_acceptance(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    await _claimed(ava, user_id, lid)
    async with databases.owner.connect() as connection:
        shown = await connection.scalar(select(whatsapp_connect_codes.c.claimed_notice_version))
    assert (shown, await _phones(databases), await _whatsapp_choices(databases)) == (
        NOTICE_VERSION,
        [],
        [],
    )
    confirmed = await _post(ava, "/v1/whatsapp/confirmations", {"whatsapp_id": lid, "phone": PHONE})
    assert confirmed.status_code == 200
    [choice] = await _whatsapp_choices(databases)
    assert (choice.user_id, choice.is_on, choice.notice_version, choice.channel) == (
        user_id,
        True,
        NOTICE_VERSION,
        "whatsapp",
    )
    assert await _phones(databases) == [PHONE]


async def test_ya_after_the_clauses_changed_connects_nothing(
    databases: Databases, ava: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The question showed the old clauses: the person sends the code again for the new."""
    user_id, lid = await ready_person(databases.app), new_lid()
    await _claimed(ava, user_id, lid)
    monkeypatch.setattr(whatsapp_confirm, "NOTICE_VERSION", NOTICE_VERSION + 1)  # "YA"'s check
    confirmed = await _post(ava, "/v1/whatsapp/confirmations", {"whatsapp_id": lid, "phone": PHONE})
    assert confirmed.status_code == 410
    assert (await _phones(databases), await _whatsapp_choices(databases)) == ([], [])


async def test_ya_refuses_a_phone_that_joined_another_account_after_the_question(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id, someone, lid = (
        await ready_person(databases.app),
        await ready_person(databases.app, telegram_user_id=None),
        new_lid(),
    )
    await _claimed(ava, user_id, lid)
    await connect_directly(databases.app, someone, new_lid(), phone=PHONE)
    confirmed = await _post(ava, "/v1/whatsapp/confirmations", {"whatsapp_id": lid, "phone": PHONE})
    assert confirmed.status_code == 410


def _signing(
    lid: str, terms_version: int = NOTICE_VERSION, is_terms_only: bool = False
) -> dict[str, str | int | bool]:
    return {
        "whatsapp_id": lid,
        "phone": OTHER_PHONE,
        "accepted_version": CURRENT_VERSION,
        "terms_version": terms_version,
        "language": "id",
        "is_terms_only": is_terms_only,
    }


async def test_a_chat_sign_up_records_the_clauses_it_showed(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    signed = (await _post(ava, "/v1/whatsapp/sign-ups", _signing(new_lid()))).json()
    [choice] = await _whatsapp_choices(databases)
    assert (str(choice.user_id), choice.notice_version, choice.channel) == (
        signed["user_id"],
        NOTICE_VERSION,
        "whatsapp",
    )


async def test_old_clauses_keep_nothing(
    databases: Databases, ava: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(whatsapp_signup, "NOTICE_VERSION", NOTICE_VERSION + 1)
    response = await _post(ava, "/v1/whatsapp/sign-ups", _signing(new_lid()))
    assert response.status_code == 409
    assert (await _phones(databases), await _whatsapp_choices(databases)) == ([], [])


async def test_a_connected_person_without_the_clauses_is_asked_for_them_in_the_chat(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """Connected before D90 (or before a newer version of the clauses): shown them again."""
    user_id, lid = await ready_person(databases.app), new_lid()
    async with databases.owner.begin() as connection:
        await connection.execute(
            whatsapp_accounts.insert().values(
                user_id=user_id, whatsapp_id=lid, connected_at=datetime.now(UTC)
            )
        )
    before = (await _post(ava, "/v1/whatsapp/people", {"whatsapp_id": lid})).json()
    known = (await _post(ava, "/v1/whatsapp/sign-ups", _signing(lid))).json()
    after = (await _post(ava, "/v1/whatsapp/people", {"whatsapp_id": lid})).json()
    assert (before["needs_agreement"], before["needs_terms"]) == (False, True)  # bug 73
    assert (known["status"], after["needs_terms"]) == ("known", False)


async def test_the_clauses_alone_record_no_agreement(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """Bug 126: a "setuju" to the clauses alone had recorded the current agreement too."""
    user_id, lid = await ready_person(databases.app, has_accepted=False), new_lid()
    await connect_directly(databases.app, user_id, lid)
    signing = _signing(lid, is_terms_only=True)
    known = (await _post(ava, "/v1/whatsapp/sign-ups", signing)).json()
    async with databases.owner.connect() as connection:
        rows = await connection.scalars(select(agreement_acceptances.c.version))
        assert (known["status"], list(rows)) == ("known", [])


async def test_the_clauses_alone_open_no_account(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    signing = _signing(new_lid(), is_terms_only=True)
    response = await _post(ava, "/v1/whatsapp/sign-ups", signing)
    assert response.status_code == 409  # the chat shows the whole agreement instead
    assert (await _phones(databases), await _whatsapp_choices(databases)) == ([], [])


async def test_telegram_people_are_never_asked_for_the_clauses(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    body = {"user_id": str(user_id), "text": "kopi 35rb", "channel": "telegram"}
    assert (await _post(ava, "/v1/entries/drafts", body)).status_code == 200
    assert await _whatsapp_choices(databases) == []


async def test_a_newer_version_of_the_clauses_is_asked_for_again(
    databases: Databases, ava: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    await connect_directly(databases.app, user_id, lid)  # accepted the clauses as they are
    monkeypatch.setattr(whatsapp_terms, "NOTICE_VERSION", NOTICE_VERSION + 1)
    person = (await _post(ava, "/v1/whatsapp/people", {"whatsapp_id": lid})).json()
    assert (person["needs_agreement"], person["needs_terms"]) == (False, True)
