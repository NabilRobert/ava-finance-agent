"""How a code request meets the sender (D86): the code is committed before the email goes,
no row lock is held while it does, a timeout after delivery leaves a code that works, and
only a refused send takes its code back. Rina's email is on an account (D92: an inbox on none
is sent nothing)."""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
from sqlalchemy import select, text

from ava.content.account_tables import email_codes
from ava.signin.email_codes import (
    IssuedCode,
    email_code_key,
    issue_email_code,
    spend_email_code,
    withdraw_email_code,
)
from ava.signin.email_sender import CodeEmail, FakeEmailSender, PlanEmail, WelcomeEmail
from ava.signin.email_terms import NOTICE_VERSION
from ava.signin.resend_sender import ResendSender

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.email_people import ask_add_code
from ...support.whatsapp_people import add_email, ready_person

RINA = "rina@example.com"
MASTER_KEY = bytes(32)


async def _rina_has_an_account(databases: Databases) -> None:
    await add_email(databases.app, await ready_person(databases.app), RINA)


@dataclass
class LockProbe:
    """A sender that looks at the code's row while "sending", from another connection."""

    databases: Databases
    found_unlocked_rows: list[int] = field(default_factory=list[int])

    async def send_code(self, email: CodeEmail) -> None:  # noqa: ARG002 (the EmailSender shape)
        async with self.databases.app.begin() as connection:
            await connection.execute(text("SET LOCAL lock_timeout = '200ms'"))
            rows = await connection.execute(select(email_codes.c.address_hash).with_for_update())
            self.found_unlocked_rows.append(len(rows.all()))

    async def send_welcome(self, email: WelcomeEmail) -> None:
        """Not used here: these tests only ask for codes."""

    async def send_plan(self, email: PlanEmail) -> bool:
        raise NotImplementedError("Not used here: these tests only ask for codes")


def _delivered_then_timed_out(delivered: list[str]) -> httpx.MockTransport:
    """Resend takes the email, then the answer never comes back."""

    def handler(request: httpx.Request) -> httpx.Response:
        delivered.append(json.loads(request.content)["subject"].rsplit(" ", 1)[-1])
        raise httpx.ReadTimeout("no answer", request=request)

    return httpx.MockTransport(handler)


async def test_the_code_is_committed_and_unlocked_while_it_is_sent(databases: Databases) -> None:
    await _rina_has_an_account(databases)
    probe = LockProbe(databases)
    async with ava_client(databases.app, email_sender=probe) as client:
        asked = await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
    assert asked.status_code == 202
    assert probe.found_unlocked_rows == [1]  # seen from outside, and not waiting on a lock


async def test_a_timeout_after_delivery_answers_sent_and_the_code_works(
    databases: Databases,
) -> None:
    await _rina_has_an_account(databases)
    delivered: list[str] = []
    sender = ResendSender(
        "re_test",
        "Yosan <masuk@example.com>",
        "https://yosan.example.com",
        transport=_delivered_then_timed_out(delivered),
    )
    async with ava_client(databases.app, email_sender=sender) as client:
        asked = await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        body = {"email": RINA, "code": delivered[0]}
        redeemed = await client.post("/v1/email-codes/redeem", json=body, headers=headers())
    assert asked.status_code == 202
    assert redeemed.status_code == 200


async def test_taking_back_an_old_code_leaves_a_newer_one_working(databases: Databases) -> None:
    key, now = email_code_key(MASTER_KEY), datetime.now(UTC)
    async with databases.app.begin() as connection:
        old = await issue_email_code(connection, key, RINA, now)
        new = await issue_email_code(connection, key, RINA, now)
        assert isinstance(old, IssuedCode) and isinstance(new, IssuedCode)
        taken_back = await withdraw_email_code(connection, key, RINA, old)
        spent = await spend_email_code(connection, key, RINA, new.code, now)
    assert taken_back is False
    assert spent is True


async def test_a_refused_resend_leaves_the_first_code_working(databases: Databases) -> None:
    """Bug 67: the first email may arrive after the second was refused. Only Account's
    add-email takes a refused code back; sign-in keeps it counted (bug 80)."""
    user_id = await ready_person(databases.app)
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        await ask_add_code(client, user_id, RINA)
        first_code = sender.last_code_to(RINA)
        sender.is_refusing = True  # Resend's quota is spent
        again = await ask_add_code(client, user_id, RINA)
        body = {"email": RINA, "code": first_code, "accepted_notice_version": NOTICE_VERSION}
        added = await client.post(f"/v1/people/{user_id}/email", json=body, headers=headers())
    assert again.status_code == 503
    assert again.json()["reason"] == "sending_paused"
    assert added.status_code == 200


async def test_a_burst_of_refused_sends_gives_every_code_back(databases: Databases) -> None:
    """Bug 69: overlapping refusals kept their counts, locking the inbox out once Resend
    was back. Account's add-email path, the one that takes codes back."""
    user_id = await ready_person(databases.app)
    sender = FakeEmailSender(is_refusing=True)
    async with ava_client(databases.app, email_sender=sender) as client:
        await asyncio.gather(*(ask_add_code(client, user_id, RINA) for _ in range(10)))
        sender.is_refusing = False
        later = [await ask_add_code(client, user_id, RINA) for _ in range(4)]
    assert [answer.status_code for answer in later] == [202, 202, 202, 429]
