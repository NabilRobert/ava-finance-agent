"""An existing account's email through Ava's routes (D92): adding it needs the email clause
accepted, which is recorded with the verified address; an inbox that is another account's
is refused, unless it's a web sign-up with no chat yet, which hands it over (bug 112); and
removing it takes the password too, unless it's the only way in."""

import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.asset_tables import feature_choices
from ava.metadata.vocabulary import ApprovalStatus, Feature
from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.email_people import add_email_by_code, ask_add_code
from ...support.whatsapp_people import add_email, ready_person, set_status

RINA = "Rina.Wulandari@example.com"
PASSWORD = "a long enough password"  # noqa: S105


@dataclass
class Account:
    """Rina's Telegram account and Ava's routes for its email."""

    client: httpx.AsyncClient
    sender: FakeEmailSender
    databases: Databases
    user_id: uuid.UUID

    async def add(self, email: str = RINA, version: int = NOTICE_VERSION) -> httpx.Response:
        return await add_email_by_code(self.client, self.sender, self.user_id, email, version)

    async def remove(self) -> httpx.Response:
        return await self.client.delete(f"/v1/people/{self.user_id}/email", headers=headers())

    async def kept_email(self) -> str | None:
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(
                select(account_emails.c.email).where(account_emails.c.user_id == self.user_id)
            )


@pytest.fixture
async def account(databases: Databases) -> AsyncGenerator[Account]:
    sender = FakeEmailSender()
    user_id = await ready_person(databases.app)  # on Telegram
    async with ava_client(databases.app, email_sender=sender) as client:
        yield Account(client, sender, databases, user_id)


async def _email_choices(account: Account) -> list[tuple[bool, int, str]]:
    async with account.databases.owner.connect() as connection:
        rows = await connection.execute(
            select(
                feature_choices.c.is_on, feature_choices.c.notice_version, feature_choices.c.channel
            ).where(
                feature_choices.c.user_id == account.user_id,
                feature_choices.c.feature == Feature.EMAIL,
            )
        )
    return [tuple(row) for row in rows]


async def test_a_telegram_person_adds_an_email_by_code(account: Account) -> None:
    added = await account.add()
    assert added.status_code == 200
    assert await account.kept_email() == RINA
    assert account.sender.sent[0].to == RINA  # as typed


async def test_adding_an_email_records_the_clause_it_accepted(account: Account) -> None:
    await account.add()
    assert await _email_choices(account) == [(True, NOTICE_VERSION, "web")]


async def test_an_older_clause_is_refused_and_no_code_is_sent(account: Account) -> None:
    asked = await ask_add_code(account.client, account.user_id, RINA, NOTICE_VERSION - 1)
    assert asked.status_code == 409
    assert account.sender.sent == []


async def test_a_wrong_code_adds_nothing_and_records_no_clause(account: Account) -> None:
    await ask_add_code(account.client, account.user_id, RINA)
    right = account.sender.last_code_to(RINA)
    body = {
        "email": RINA,
        "code": "000000" if right != "000000" else "111111",
        "accepted_notice_version": NOTICE_VERSION,
    }
    wrong = await account.client.post(
        f"/v1/people/{account.user_id}/email", json=body, headers=headers()
    )
    assert wrong.status_code == 401
    assert (await account.kept_email(), await _email_choices(account)) == (None, [])


async def test_an_inbox_that_is_another_accounts_is_refused(account: Account) -> None:
    other = await ready_person(account.databases.app, telegram_user_id=777)
    await add_email(account.databases.app, other, RINA.lower())
    taken = await account.add()
    assert taken.status_code == 409
    assert await _email_choices(account) == []


async def _pending_signup(databases: Databases, status: ApprovalStatus) -> uuid.UUID:
    """A web sign-up with RINA's address and no chat, in the given status."""
    signup = await ready_person(databases.app, telegram_user_id=None, username=None)
    await set_status(databases.app, signup, status)
    await add_email(databases.app, signup, RINA.lower())
    return signup


async def _email_of(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(account_emails.c.email).where(account_emails.c.user_id == user_id)
        )


async def test_an_address_on_an_unconnected_signup_is_handed_over(account: Account) -> None:
    """Bug 112: the code proves the inbox, so its sign-up with no chat gives the address up."""
    signup = await _pending_signup(account.databases, ApprovalStatus.PENDING)
    added = await account.add()
    assert added.status_code == 200
    assert await account.kept_email() == RINA
    assert await _email_of(account.databases, signup) is None


async def test_a_wrong_code_hands_no_address_over(account: Account) -> None:
    signup = await _pending_signup(account.databases, ApprovalStatus.PENDING)
    await ask_add_code(account.client, account.user_id, RINA)
    body = {"email": RINA, "code": "000000", "accepted_notice_version": NOTICE_VERSION}
    await account.client.post(f"/v1/people/{account.user_id}/email", json=body, headers=headers())
    assert await _email_of(account.databases, signup) == RINA.lower()


async def test_a_declined_accounts_address_is_never_taken(account: Account) -> None:
    signup = await _pending_signup(account.databases, ApprovalStatus.DECLINED)
    taken = await account.add()
    assert taken.status_code == 409
    assert await _email_of(account.databases, signup) == RINA.lower()


async def test_a_code_for_an_unknown_person_is_never_sent(account: Account) -> None:
    asked = await ask_add_code(account.client, uuid.uuid4(), RINA)
    assert asked.status_code == 404
    assert account.sender.sent == []


async def test_removing_the_email_takes_the_password_and_ends_sessions(account: Account) -> None:
    await account.add()
    path = f"/v1/people/{account.user_id}/password"
    await account.client.put(path, json={"password": PASSWORD}, headers=headers())
    removed = await account.remove()
    assert removed.status_code == 200
    assert "session_from" in removed.json()
    assert await account.kept_email() is None


async def test_the_only_way_in_can_not_be_removed(databases: Databases) -> None:
    """An email-only account from before D92 would be locked out."""
    user_id = await ready_person(databases.app, telegram_user_id=None)
    await add_email(databases.app, user_id, RINA.lower())
    async with ava_client(databases.app) as client:
        refused = await client.delete(f"/v1/people/{user_id}/email", headers=headers())
    assert refused.status_code == 409
