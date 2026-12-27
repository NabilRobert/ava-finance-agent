"""The web sign-in notice a WhatsApp-only person is owed (D117): queued by the sign-in
itself, one however many sign-ins there were, and never kept for someone Telegram tells."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin.email_sender import FakeEmailSender
from ava.signin.password_notices import remove_password_after_not_me
from ava.signin.signin_notices import (
    mark_signin_notice_told,
    owed_signin_notice,
    queue_signin_notice,
)

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.email_people import add_email_by_code
from ...support.whatsapp_people import add_email, connected_person, ready_person

RINA = "rina@example.com"
PASSWORD = "kopi susu tiap pagi"  # noqa: S105 (a test password)
WRONG = "bukan ini kata sandinya"
FIRST = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)


async def _take(databases: Databases, user_id: uuid.UUID) -> datetime | None:
    """Read and, as a reply that went, marked told."""
    async with databases.app.begin() as connection:
        owed = await owed_signin_notice(connection, user_id)
        if owed is not None:
            await mark_signin_notice_told(connection, user_id, owed)
        return owed


async def _queue(databases: Databases, user_id: uuid.UUID, now: datetime) -> None:
    async with databases.app.begin() as connection:
        await queue_signin_notice(connection, user_id, now)


async def _whatsapp_only(databases: Databases) -> uuid.UUID:
    user_id, _ = await connected_person(databases.app, telegram_user_id=None)
    return user_id


class SignIns:
    """Rina's email and password, and the ways they sign in."""

    def __init__(self, client: httpx.AsyncClient, sender: FakeEmailSender) -> None:
        self.client = client
        self.sender = sender

    async def by_code(self) -> httpx.Response:
        await self.client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        body = {"email": RINA, "code": self.sender.last_code_to(RINA)}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    async def by_password(self, password: str = PASSWORD) -> httpx.Response:
        body = {"email": RINA, "password": password}
        return await self.client.post("/v1/password-signin", json=body, headers=headers())

    async def set_password(self, user_id: uuid.UUID) -> None:
        path = f"/v1/people/{user_id}/password"
        await self.client.put(path, json={"password": PASSWORD}, headers=headers())


@pytest.fixture
async def sign_ins(databases: Databases) -> AsyncGenerator[SignIns]:
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        yield SignIns(client, sender)


async def test_an_email_code_sign_in_is_owed_once(databases: Databases, sign_ins: SignIns) -> None:
    person = await _whatsapp_only(databases)
    await add_email_by_code(sign_ins.client, sign_ins.sender, person, RINA)
    assert await _take(databases, person) is None  # adding an email signs nobody in
    before = datetime.now(UTC)
    assert (await sign_ins.by_code()).status_code == 200
    owed = await _take(databases, person)
    assert owed is not None and owed >= before
    assert await _take(databases, person) is None


async def test_a_password_sign_in_is_owed_and_a_wrong_password_is_not(
    databases: Databases, sign_ins: SignIns
) -> None:
    person = await _whatsapp_only(databases)
    await add_email_by_code(sign_ins.client, sign_ins.sender, person, RINA)
    await sign_ins.set_password(person)
    assert (await sign_ins.by_password(WRONG)).status_code == 401
    assert await _take(databases, person) is None
    assert (await sign_ins.by_password()).status_code == 200
    assert await _take(databases, person) is not None


@pytest.mark.parametrize("has_whatsapp", [True, False])
async def test_a_person_with_telegram_is_owed_nothing(
    databases: Databases, sign_ins: SignIns, has_whatsapp: bool
) -> None:
    if has_whatsapp:
        person, _ = await connected_person(databases.app)
    else:
        person = await ready_person(databases.app)
    await add_email(databases.app, person, RINA)
    assert (await sign_ins.by_code()).status_code == 200
    assert await _take(databases, person) is None  # the web tells their Telegram


async def test_several_sign_ins_owe_one_notice_with_the_first_time(databases: Databases) -> None:
    """The first, so a stranger's sign-in isn't hidden by the person's own later one."""
    person = await _whatsapp_only(databases)
    for hours in range(3):
        await _queue(databases, person, FIRST + timedelta(hours=hours))
    assert await _take(databases, person) == FIRST
    assert await _take(databases, person) is None


async def test_several_sign_ins_at_once_all_work_and_owe_one_notice(
    databases: Databases, sign_ins: SignIns
) -> None:
    person = await _whatsapp_only(databases)
    await add_email_by_code(sign_ins.client, sign_ins.sender, person, RINA)
    await sign_ins.set_password(person)
    answers = await asyncio.gather(*(sign_ins.by_password() for _ in range(4)))
    assert [answer.status_code for answer in answers] == [200] * 4
    assert await _take(databases, person) is not None
    assert await _take(databases, person) is None  # one notice covers all four


async def test_the_time_comes_on_the_persons_own_clock(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == person).values(time_zone="Asia/Tokyo")
        )
    await _queue(databases, person, FIRST)
    owed = await _take(databases, person)
    assert owed is not None and owed.isoformat() == "2026-12-26T16:02:00+09:00"


async def test_not_me_to_a_password_drops_a_waiting_sign_in_too(databases: Databases) -> None:
    person = await _whatsapp_only(databases)
    await _queue(databases, person, FIRST)
    async with databases.app.begin() as connection:
        await remove_password_after_not_me(connection, person, datetime.now(UTC))
    assert await _take(databases, person) is None


async def test_not_me_during_a_password_sign_in_waits_its_turn(databases: Databases) -> None:
    """A sign-in locks the email's row, then the person's. "Not me" takes them in the same
    order, so it waits; the other way round, each would hold what the other needs."""
    person = await _whatsapp_only(databases)
    await add_email(databases.app, person, RINA)
    mine = account_emails.c.user_id == person

    async def say_not_me() -> datetime | None:
        async with databases.app.begin() as connection:
            return await remove_password_after_not_me(connection, person, datetime.now(UTC))

    async with databases.app.begin() as signing_in:
        await signing_in.execute(select(account_emails).where(mine).with_for_update())
        not_me = asyncio.create_task(say_not_me())
        await asyncio.sleep(0.3)  # time for it to reach the lock it waits on
        await queue_signin_notice(signing_in, person, FIRST)
    assert await not_me is not None
