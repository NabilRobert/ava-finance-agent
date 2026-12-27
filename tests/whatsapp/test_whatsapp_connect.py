"""Connecting a WhatsApp by a code (D71, W3): one use, 5 minutes, kept hashed, confirmed with
"YA" from the chat that sent it, and never onto a second account."""

import hashlib
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from ava.content.whatsapp_tables import whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp.confirm import confirm_connect
from ava.whatsapp.connect import (
    CONNECT_CODE_LIFETIME,
    WhatsAppChat,
    claim_connect_code,
    create_connect_code,
    masked_account,
)

from ..conftest import Databases
from ..support.ava_client import OPERATOR_CONTACT, ava_client, headers
from ..support.whatsapp_people import (
    TELEGRAM_ID,
    connect_directly,
    ready_person,
    set_status,
    whatsapp_id_of,
)

# Any 32 bytes: these tests make and claim codes themselves, past the API.
MASTER_KEY = b"w" * 32
NUMBER = "628000000001"
LID = "111222333@lid"
OTHER_LID = "444555666@lid"


@pytest.fixture
async def ava(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[httpx.AsyncClient]:
    monkeypatch.setenv("AVA_WHATSAPP_NUMBER", NUMBER)
    async with ava_client(databases.app) as client:
        yield client


async def _code(ava: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    response = await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.status_code == 200
    return str(response.json()["code"])


async def _claim(ava: httpx.AsyncClient, code: str, chat: str = LID) -> dict[str, object]:
    body = {"code": code, "whatsapp_id": chat, "phone": "628111"}
    return (await ava.post("/v1/whatsapp/claims", json=body, headers=headers())).json()


async def _confirm(ava: httpx.AsyncClient, chat: str = LID) -> httpx.Response:
    return await ava.post(
        "/v1/whatsapp/confirmations", json={"whatsapp_id": chat}, headers=headers()
    )


async def _owner(ava: httpx.AsyncClient, chat: str = LID) -> str | None:
    body = {"whatsapp_id": chat}
    return (await ava.post("/v1/whatsapp/people", json=body, headers=headers())).json()["user_id"]


async def test_a_code_is_six_digits_for_five_minutes_with_yosans_number(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    answer = (await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())).json()
    assert len(answer["code"]) == 6
    assert answer["code"].isdigit()
    assert (answer["minutes"], answer["number"]) == (5, NUMBER)


async def test_the_code_comes_with_a_link_that_opens_the_chat_with_it_typed(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    answer = (await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())).json()
    assert answer["link"] == f"https://wa.me/{NUMBER}?text=HUBUNGKAN%20{answer['code']}"


async def test_no_code_while_whatsapp_is_off(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    async with ava_client(databases.app) as ava:
        response = await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
        state = (await ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())).json()
    assert response.status_code == 404
    nothing = {"chat_link": None, "connected_at": None, "is_only_way_in": False}
    nothing |= {"is_only_chat": False, "is_move_waiting": False}
    nothing |= {"operator_contact": OPERATOR_CONTACT}
    assert state == {"is_on": False, **nothing}


async def test_someone_not_let_in_gets_no_code(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    response = await ava.post(f"/v1/people/{user_id}/whatsapp/codes", headers=headers())
    assert response.json()["status"] == "refused"


async def test_the_code_is_kept_only_as_a_keyed_hash(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """A plain SHA-256 of 6 digits gave the code back from a database copy by trying all
    10**6 (bug 129): the stored hash needs Yosan's key too."""
    user_id = await ready_person(databases.app)
    code = await _code(ava, user_id)
    async with databases.owner.connect() as connection:
        stored = await connection.scalar(select(whatsapp_connect_codes.c.code_hash))
    assert stored is not None
    assert code not in stored
    assert stored != hashlib.sha256(code.encode()).hexdigest()


async def test_the_code_asks_back_with_the_account_masked(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    claimed = await _claim(ava, await _code(ava, user_id))
    assert claimed == {"status": "ask", "account": "@r***a"}


async def test_ya_connects_the_chat_and_the_page_sees_it(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    await _claim(ava, await _code(ava, user_id))
    confirmed = await _confirm(ava)
    state = (await ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())).json()
    answer = confirmed.json()
    told = answer.pop("owner_telegram")  # Telegram is told of it at once (bug 138d)
    assert answer == {
        "status": "connected",
        "user_id": str(user_id),
        "is_newcomer": False,  # already in: only a waiting web sign-up is a newcomer (D87)
        "operator_contact": None,  # only a held move names whom to ask (bug 138)
    }
    assert (told["telegram_user_id"], told["language"]) == (TELEGRAM_ID, "id")
    assert await _owner(ava) == str(user_id)
    assert state["connected_at"] is not None


async def test_a_wrong_code_connects_nothing(databases: Databases, ava: httpx.AsyncClient) -> None:
    user_id = await ready_person(databases.app)
    code = await _code(ava, user_id)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert (await _claim(ava, wrong))["status"] == "unknown"
    assert (await _confirm(ava)).status_code == 410


async def test_ya_without_a_code_connects_nothing(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    await ready_person(databases.app)
    assert (await _confirm(ava)).status_code == 410
    assert await _owner(ava) is None


async def test_a_code_works_once(databases: Databases, ava: httpx.AsyncClient) -> None:
    user_id = await ready_person(databases.app)
    code = await _code(ava, user_id)
    await _claim(ava, code)
    await _confirm(ava)
    assert (await _claim(ava, code, OTHER_LID))["status"] == "unknown"


async def test_a_code_held_by_one_chat_cannot_be_taken_by_another(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    code = await _code(ava, user_id)
    await _claim(ava, code)
    assert (await _claim(ava, code, OTHER_LID))["status"] == "unknown"
    assert (await _confirm(ava, OTHER_LID)).status_code == 410


async def test_a_new_code_replaces_the_old_one(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    old = await _code(ava, user_id)
    new = await _code(ava, user_id)
    if old != new:
        assert (await _claim(ava, old))["status"] == "unknown"
    assert (await _claim(ava, new))["status"] == "ask"


async def test_a_whatsapp_on_one_account_cannot_join_another(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    first = await ready_person(databases.app, telegram_user_id=1)
    second = await ready_person(databases.app, telegram_user_id=2)
    await connect_directly(databases.app, first, LID)
    assert (await _claim(ava, await _code(ava, second)))["status"] == "taken"
    assert await whatsapp_id_of(databases.app, second) is None


async def test_a_new_holder_on_a_lid_connects_past_an_old_number_row_and_leaves_it(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """Bug 125: a row kept as <number>@c.us may be the number's last holder. Whoever writes
    from a LID with that number now can connect their own account. The old row stays for the
    admin to reconcile, never dropped by itself (bug hunt 118), and the LID reaches only
    the new account."""
    first = await ready_person(databases.app, telegram_user_id=1)
    second = await ready_person(databases.app, telegram_user_id=2)
    await connect_directly(databases.app, first, "628111@c.us", phone="628111")
    assert (await _claim(ava, await _code(ava, second)))["status"] == "ask"
    body = {"whatsapp_id": LID, "phone": "628111"}  # the service sends the phone with "ya"
    confirmed = await ava.post("/v1/whatsapp/confirmations", json=body, headers=headers())
    assert confirmed.status_code == 200
    assert await whatsapp_id_of(databases.app, second) == LID
    assert await whatsapp_id_of(databases.app, first) == "628111@c.us"


async def test_a_phone_on_its_lid_cannot_join_another_account_by_its_number(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """Bug 59b: the same phone writing as <number>@c.us (WAHA couldn't look its LID up) never
    joins a second account. Since bug hunt 115 a chat named by its number links to nothing,
    and is told so before its code is looked at, so it learns nothing about the code."""
    first = await ready_person(databases.app, telegram_user_id=1)
    second = await ready_person(databases.app, telegram_user_id=2)
    await connect_directly(databases.app, first, LID, phone="628111")
    assert (await _claim(ava, await _code(ava, second), "628111@c.us"))["status"] == "no_lid"
    assert (await _confirm(ava, "628111@c.us")).status_code != 200
    assert await whatsapp_id_of(databases.app, second) is None
    assert await whatsapp_id_of(databases.app, first) == LID


async def test_a_phone_on_its_lid_cannot_join_another_account_from_a_second_lid(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    """Bug 59b, for a chat with a LID: the phone kept on the first account's LID refuses a
    second account's code from another LID with that phone."""
    first = await ready_person(databases.app, telegram_user_id=1)
    second = await ready_person(databases.app, telegram_user_id=2)
    await connect_directly(databases.app, first, LID, phone="628111")
    assert (await _claim(ava, await _code(ava, second), OTHER_LID))["status"] == "taken"
    assert await whatsapp_id_of(databases.app, second) is None


async def test_an_account_declined_meanwhile_is_not_connected(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    await _claim(ava, await _code(ava, user_id))
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    assert (await _confirm(ava)).status_code == 410


async def test_disconnecting_forgets_the_chat(databases: Databases, ava: httpx.AsyncClient) -> None:
    user_id = await ready_person(databases.app)
    await connect_directly(databases.app, user_id, LID, phone="628111")
    removed = await ava.delete(f"/v1/people/{user_id}/whatsapp", headers=headers())
    again = await ava.delete(f"/v1/people/{user_id}/whatsapp", headers=headers())
    assert (removed.status_code, again.status_code) == (200, 404)
    assert await _owner(ava) is None


async def test_no_answer_names_the_phone_number(
    databases: Databases, ava: httpx.AsyncClient
) -> None:
    user_id = await ready_person(databases.app)
    await _claim(ava, await _code(ava, user_id))
    await _confirm(ava)
    lookup = await ava.post(
        "/v1/whatsapp/people", json={"whatsapp_id": LID, "phone": "628111"}, headers=headers()
    )
    state = await ava.get(f"/v1/people/{user_id}/whatsapp", headers=headers())
    assert "628111" not in lookup.text + state.text


@pytest.mark.parametrize(
    "chat", ["someone@g.us", "status@broadcast", "../x@lid", "@lid", "1" * 60 + "@lid"]
)
async def test_only_a_direct_chat_id_is_accepted(ava: httpx.AsyncClient, chat: str) -> None:
    response = await ava.post("/v1/whatsapp/people", json={"whatsapp_id": chat}, headers=headers())
    assert response.status_code == 422


async def test_a_code_expires_after_five_minutes(databases: Databases) -> None:
    user_id, now = await ready_person(databases.app), datetime.now(UTC)
    async with databases.app.begin() as connection:
        code = (await create_connect_code(connection, MASTER_KEY, user_id, now)).code
    late = now + CONNECT_CODE_LIFETIME + timedelta(seconds=1)
    async with databases.app.begin() as connection:
        claimed = await claim_connect_code(
            connection, MASTER_KEY, code, WhatsAppChat(LID, None), late
        )
    assert claimed.status == "unknown"


async def test_ya_after_the_five_minutes_connects_nothing(databases: Databases) -> None:
    user_id, now = await ready_person(databases.app), datetime.now(UTC)
    async with databases.app.begin() as connection:
        code = (await create_connect_code(connection, MASTER_KEY, user_id, now)).code
        await claim_connect_code(connection, MASTER_KEY, code, WhatsAppChat(LID, None), now)
    late = now + CONNECT_CODE_LIFETIME + timedelta(seconds=1)
    async with databases.app.begin() as connection:
        assert (
            await confirm_connect(connection, WhatsAppChat(LID, None), late, is_web_signup_on=False)
            is None
        )


@pytest.mark.parametrize(
    ("display_name", "username", "email", "masked"),
    [
        ("Rina", "rina", "rina@gmail.com", "@r***a"),
        ("Rina", None, "rina@gmail.com", "r***@gmail.com"),
        ("Rina", None, None, "R***a"),
        ("A", None, None, "A***"),
        (None, None, None, "***"),
    ],
)
def test_the_account_is_masked_username_first_then_email_then_name(
    display_name: str | None, username: str | None, email: str | None, masked: str
) -> None:
    assert masked_account(display_name, username, email) == masked
