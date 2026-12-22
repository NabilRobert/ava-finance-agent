"""Email sign-in for existing accounts through Ava's routes (D74, D92): a code signs into the
account an inbox is on, email never opens an account, and nothing says whether an email is
known: the same answer, no email and no quota spent for an inbox on no account."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import func, select

from ava.api.email import code_sent
from ava.content.tables import users
from ava.signin import email_codes
from ava.signin.email_sender import FakeEmailSender
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.email_people import add_email_by_code
from tests.support.whatsapp_people import add_email, ready_person

RINA = "Rina.Wulandari@example.com"  # as typed; a domain is lower-cased anyway
STRANGER = "nobody@example.com"
GUESSED = "123456"
BUSY = "busy.inbox@example.com"


@dataclass
class Inbox:
    """Ava's email sign-in routes, and the fake sender that shows what was mailed."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def redeem(self, code: str, email: str = RINA) -> httpx.Response:
        body = {"email": email, "code": code}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    async def sign_in(self, email: str = RINA) -> httpx.Response:
        await self.ask_code(email)
        return await self.redeem(self.sender.last_code_to(email), email)

    async def people(self) -> int:
        async with self.databases.app.connect() as connection:
            return await connection.scalar(select(func.count()).select_from(users)) or 0


async def _person_with(inbox: Inbox, email: str = RINA) -> uuid.UUID:
    user_id = await ready_person(inbox.databases.app)  # on Telegram
    await add_email_by_code(inbox.client, inbox.sender, user_id, email)
    inbox.sender.sent.clear()
    return user_id


@pytest.fixture
async def inbox(databases: Databases) -> AsyncGenerator[Inbox]:
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        yield Inbox(client, sender, databases)


async def test_a_code_signs_into_the_account_the_inbox_is_on(inbox: Inbox) -> None:
    user_id = await _person_with(inbox)
    signed_in = await inbox.sign_in()
    assert signed_in.status_code == 200
    assert signed_in.json()["user_id"] == str(user_id)
    assert "is_new" not in signed_in.json()


async def test_gmail_aliases_reach_one_account(inbox: Inbox) -> None:
    user_id = await _person_with(inbox, "r.ina+yosan@gmail.com")
    signed_in = await inbox.sign_in("Rina@googlemail.com")
    assert signed_in.json()["user_id"] == str(user_id)


async def test_an_unknown_inbox_gets_the_same_answer_and_no_email(inbox: Inbox) -> None:
    await _person_with(inbox)
    known = await inbox.ask_code()
    unknown = await inbox.ask_code(STRANGER)
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [email.to for email in inbox.sender.sent] == [RINA]


async def test_an_unknown_inbox_is_limited_like_a_known_one(inbox: Inbox) -> None:
    answers = [await inbox.ask_code(STRANGER) for _ in range(4)]
    assert [answer.status_code for answer in answers] == [202, 202, 202, 429]
    assert inbox.sender.sent == []


async def test_a_right_code_for_an_unknown_inbox_creates_nobody(
    inbox: Inbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its code is never sent, so only a guess could be right: it reads like a used code."""

    def always_the_guess(digits: int) -> str:
        return GUESSED[:digits]

    monkeypatch.setattr(email_codes, "random_code", always_the_guess)
    before = await inbox.people()
    await inbox.ask_code(STRANGER)
    guessed = await inbox.redeem(GUESSED, STRANGER)
    assert guessed.status_code == 410
    assert await inbox.people() == before


async def test_a_wrong_code_says_the_tries_left_and_the_fifth_ends_it(inbox: Inbox) -> None:
    await _person_with(inbox)
    await inbox.ask_code()
    right = inbox.sender.last_code_to(RINA)
    wrong = "000000" if right != "000000" else "111111"
    answers = [await inbox.redeem(wrong) for _ in range(5)]
    assert [a.json().get("tries_left") for a in answers[:4]] == [4, 3, 2, 1]
    assert answers[4].status_code == 410
    assert (await inbox.redeem(right)).status_code == 410  # the right one is dead too


async def test_a_spent_code_works_once(inbox: Inbox) -> None:
    await _person_with(inbox)
    await inbox.ask_code()
    code = inbox.sender.last_code_to(RINA)
    assert (await inbox.redeem(code)).status_code == 200
    assert (await inbox.redeem(code)).status_code == 410


async def test_a_new_code_replaces_the_old_one(inbox: Inbox) -> None:
    await _person_with(inbox)
    await inbox.ask_code()
    old = inbox.sender.last_code_to(RINA)
    await inbox.ask_code()
    new = inbox.sender.last_code_to(RINA)
    if old != new:
        assert (await inbox.redeem(old)).status_code == 401
    assert (await inbox.redeem(new)).status_code == 200


async def test_requests_sent_together_still_get_three_codes(inbox: Inbox) -> None:
    """Bug 68: with no row yet there was nothing to lock, and every request was sent. The
    email is kept directly, so adding it spent none of the inbox's codes."""
    await add_email(inbox.databases.app, await ready_person(inbox.databases.app), BUSY)
    answers = await asyncio.gather(*(inbox.ask_code(BUSY) for _ in range(10)))
    assert sorted(answer.status_code for answer in answers) == [202] * 3 + [429] * 7
    assert len(inbox.sender.sent) == 3


async def test_a_refused_send_still_answers_as_sent(inbox: Inbox) -> None:
    """A different answer would tell a known inbox apart, so only the log says so."""
    await _person_with(inbox)
    inbox.sender.is_refusing = True  # Resend's quota is spent
    refused = await inbox.ask_code()
    assert (refused.status_code, refused.json()) == (202, code_sent().model_dump())


async def test_a_refusing_sender_counts_known_and_unknown_inboxes_alike(inbox: Inbox) -> None:
    """Bug 80: giving a refused code back let only a known inbox ask a fourth time. The
    email is kept directly, so adding it spent none of the inbox's codes."""
    await add_email(inbox.databases.app, await ready_person(inbox.databases.app), RINA)
    inbox.sender.is_refusing = True  # Resend's rate limit or the day's quota
    known = [(await inbox.ask_code()).status_code for _ in range(4)]
    unknown = [(await inbox.ask_code(STRANGER)).status_code for _ in range(4)]
    assert known == unknown == [202, 202, 202, 429]


async def test_something_that_isnt_an_email_is_refused(inbox: Inbox) -> None:
    answer = await inbox.ask_code("rina at example")
    assert answer.status_code == 422
    assert inbox.sender.sent == []


async def test_without_a_sender_no_code_is_pretended(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
    assert answer.status_code == 503
    assert "RESEND_API_KEY" in answer.json()["detail"]
