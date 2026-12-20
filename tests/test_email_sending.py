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
from ava.email_codes import (
    IssuedCode,
    email_code_key,
    issue_email_code,
    spend_email_code,
    withdraw_email_code,
)
from ava.email_sender import CodeEmail, FakeEmailSender
from ava.resend_sender import ResendSender
from tests.ava_client import ava_client, headers
from tests.conftest import Databases
from tests.whatsapp_people import add_email, ready_person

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
        "re_test", "Yosan <masuk@example.com>", _delivered_then_timed_out(delivered)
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
    """Bug 67: the first email may arrive after the second was refused. The refusal
    answers like a sent code (D92), so it can't tell a known inbox apart."""
    await _rina_has_an_account(databases)
    sender = FakeEmailSender()
    async with ava_client(databases.app, email_sender=sender) as client:
        await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        first_code = sender.last_code_to(RINA)
        sender.is_refusing = True  # Resend's quota is spent
        again = await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
        body = {"email": RINA, "code": first_code}
        redeemed = await client.post("/v1/email-codes/redeem", json=body, headers=headers())
    assert again.status_code == 202
    assert redeemed.status_code == 200


async def test_a_burst_of_refused_sends_gives_every_code_back(databases: Databases) -> None:
    """Bug 69: overlapping refusals kept their counts, locking the inbox out once Resend
    was back."""
    await _rina_has_an_account(databases)
    sender = FakeEmailSender(is_refusing=True)
    async with ava_client(databases.app, email_sender=sender) as client:
        await asyncio.gather(
            *(
                client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
                for _ in range(10)
            )
        )
        sender.is_refusing = False
        later = [
            await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
            for _ in range(4)
        ]
    assert [answer.status_code for answer in later] == [202, 202, 202, 429]
