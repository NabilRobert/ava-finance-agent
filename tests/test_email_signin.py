"""Email sign-in and sign-up through Ava's routes (D74): a code opens or signs into the
account behind an inbox, one account per inbox, and nothing says whether an email is known.
"""

import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.email_sender import FakeEmailSender
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases

RINA = "Rina.Wulandari@example.com"  # as typed; a domain is lower-cased anyway


@dataclass
class Inbox:
    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases

    async def ask_code(self, email: str = RINA) -> httpx.Response:
        return await self.client.post("/v1/email-codes", json={"email": email}, headers=headers())

    async def redeem(self, code: str, email: str = RINA) -> httpx.Response:
        body = {"email": email, "code": code}
        return await self.client.post("/v1/email-codes/redeem", json=body, headers=headers())

    async def sign_up(self, email: str = RINA) -> dict[str, object]:
        await self.ask_code(email)
        return (await self.redeem(self.sender.last_code_to(email), email)).json()


@pytest.fixture
async def inbox(databases: Databases) -> AsyncGenerator[Inbox]:
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        yield Inbox(client, sender, databases)


async def test_a_code_for_a_new_inbox_opens_a_pending_account(inbox: Inbox) -> None:
    answer = await inbox.ask_code()
    opened = await inbox.redeem(inbox.sender.last_code_to(RINA))
    assert answer.status_code == 202
    assert opened.json()["is_new"] is True
    assert opened.json()["status"] == "pending"  # until the agreement and a chat
    assert opened.json()["telegram_user_id"] is None


async def test_a_code_for_a_known_inbox_signs_into_that_account(inbox: Inbox) -> None:
    first = await inbox.sign_up()
    again = await inbox.sign_up()
    assert again["is_new"] is False
    assert again["user_id"] == first["user_id"]


async def test_gmail_aliases_reach_one_account(inbox: Inbox) -> None:
    first = await inbox.sign_up("r.ina+yosan@gmail.com")
    again = await inbox.sign_up("Rina@googlemail.com")
    assert again["user_id"] == first["user_id"]


async def test_the_code_goes_to_the_address_as_typed(inbox: Inbox) -> None:
    await inbox.sign_up("r.ina+yosan@gmail.com")
    async with inbox.databases.app.connect() as connection:
        kept = (await connection.execute(select(account_emails))).one()
    assert inbox.sender.sent[0].to == "r.ina+yosan@gmail.com"
    assert (kept.email, kept.email_key) == ("r.ina+yosan@gmail.com", "rina@gmail.com")


async def test_a_wrong_code_says_the_tries_left_and_the_fifth_ends_it(inbox: Inbox) -> None:
    await inbox.ask_code()
    right = inbox.sender.last_code_to(RINA)
    wrong = "000000" if right != "000000" else "111111"
    answers = [await inbox.redeem(wrong) for _ in range(5)]
    assert [a.json().get("tries_left") for a in answers[:4]] == [4, 3, 2, 1]
    assert answers[4].status_code == 410
    assert (await inbox.redeem(right)).status_code == 410  # the right one is dead too


async def test_a_spent_code_works_once(inbox: Inbox) -> None:
    await inbox.ask_code()
    code = inbox.sender.last_code_to(RINA)
    assert (await inbox.redeem(code)).status_code == 200
    assert (await inbox.redeem(code)).status_code == 410


async def test_a_new_code_replaces_the_old_one(inbox: Inbox) -> None:
    await inbox.ask_code()
    old = inbox.sender.last_code_to(RINA)
    await inbox.ask_code()
    new = inbox.sender.last_code_to(RINA)
    if old != new:
        assert (await inbox.redeem(old)).status_code == 401
    assert (await inbox.redeem(new)).status_code == 200


async def test_a_fourth_code_in_15_minutes_is_refused_with_the_wait(inbox: Inbox) -> None:
    answers = [await inbox.ask_code("rina@gmail.com") for _ in range(3)]
    fourth = await inbox.ask_code("r.ina@gmail.com")  # the same inbox
    assert [a.status_code for a in answers] == [202, 202, 202]
    assert fourth.status_code == 429
    assert fourth.json()["minutes_left"] == 15
    assert len(inbox.sender.sent) == 3


async def test_requests_sent_together_to_a_new_inbox_still_get_three_codes(
    inbox: Inbox,
) -> None:
    """Bug 68: with no row yet there was nothing to lock, and every request was sent."""
    answers = await asyncio.gather(*(inbox.ask_code("new.inbox@example.com") for _ in range(10)))
    assert sorted(answer.status_code for answer in answers) == [202] * 3 + [429] * 7
    assert len(inbox.sender.sent) == 3


async def test_a_refused_send_says_try_later_and_spends_no_code(inbox: Inbox) -> None:
    inbox.sender.is_refusing = True  # Resend's quota is spent
    refused = [await inbox.ask_code() for _ in range(4)]
    inbox.sender.is_refusing = False
    later = await inbox.ask_code()
    assert {answer.status_code for answer in refused} == {503}
    assert refused[0].json()["reason"] == "sending_paused"
    assert "Telegram" in refused[0].json()["detail"]
    assert later.status_code == 202  # the refused tries didn't use up the inbox's 3 codes


async def test_known_and_unknown_emails_get_the_same_answer(inbox: Inbox) -> None:
    await inbox.sign_up()
    known = await inbox.ask_code()
    unknown = await inbox.ask_code("nobody@example.com")
    assert known.json() == unknown.json()
    assert known.status_code == unknown.status_code == 202


async def test_something_that_isnt_an_email_is_refused(inbox: Inbox) -> None:
    answer = await inbox.ask_code("rina at example")
    assert answer.status_code == 422
    assert inbox.sender.sent == []


async def test_without_a_sender_no_code_is_pretended(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        answer = await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
    assert answer.status_code == 503
    assert "RESEND_API_KEY" in answer.json()["detail"]


async def test_a_telegram_person_adds_an_email_by_code(inbox: Inbox) -> None:
    user_id = await add_person(inbox.databases.app)
    await inbox.ask_code()
    body = {"email": RINA, "code": inbox.sender.last_code_to(RINA)}
    added = await inbox.client.post(f"/v1/people/{user_id}/email", json=body, headers=headers())
    signed_in = await inbox.sign_up()
    assert added.status_code == 200
    assert signed_in["user_id"] == str(user_id)  # the web sign-up lands in their account


async def test_an_inbox_that_is_another_accounts_is_refused(inbox: Inbox) -> None:
    await inbox.sign_up()
    other = await add_person(inbox.databases.app)
    await inbox.ask_code()
    body = {"email": RINA, "code": inbox.sender.last_code_to(RINA)}
    taken = await inbox.client.post(f"/v1/people/{other}/email", json=body, headers=headers())
    assert taken.status_code == 409
