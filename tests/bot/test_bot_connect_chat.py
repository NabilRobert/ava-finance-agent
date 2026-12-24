"""Connect Telegram in the bot (D73): an email sign-up's link, opened in Telegram, asks with
the masked email; Connect links the account and lets it in, and Not me links nothing.
"""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from bot.connect_lines import EN

from ..conftest import Databases
from ..support.blocked_people import list_telegram_as_blocked
from ..support.bot_conversation import PERSON_ID, Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

EMAIL = "tester@example.com"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _email_account(talk: Conversation) -> uuid.UUID:
    """An account opened on the web by email: pending, with no Telegram yet."""
    user_id, now = uuid.uuid4(), datetime.now(UTC)
    async with talk.databases.app.begin() as connection:
        await connection.execute(
            users.insert().values(user_id=user_id, created_at=now, approval_status="pending")
        )
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id, email=EMAIL, email_key=EMAIL, verified_at=now
            )
        )
    return user_id


async def _connect_link(talk: Conversation, user_id: uuid.UUID) -> str:
    answer = await talk.client.call("POST", f"/v1/people/{user_id}/chat-connect")
    return str(answer.json()["token"])


async def _account(talk: Conversation, user_id: uuid.UUID) -> tuple[int | None, str]:
    async with talk.databases.app.connect() as connection:
        row = (
            await connection.execute(
                select(users.c.telegram_user_id, users.c.approval_status).where(
                    users.c.user_id == user_id
                )
            )
        ).one()
    return row.telegram_user_id, str(row.approval_status)


async def test_the_bot_asks_with_the_masked_email(talk: Conversation) -> None:
    token = await _connect_link(talk, await _email_account(talk))
    await talk.person.say(f"/start connect_{token}")
    assert talk.seen()[-1] == EN.question.format(email="t***@example.com")


async def test_a_pasted_start_connect_with_extra_spaces_claims_the_token_like_the_link(
    talk: Conversation,
) -> None:
    """Where the t.me link can't open the app (Telegram Web), the person types or pastes the
    command. The link itself arrives as the same "/start connect_<token>" text, so the test
    above covers typing it exactly; this one adds the stray spaces a hand-typed copy picks up,
    which aiogram's command split absorbs."""
    token = await _connect_link(talk, await _email_account(talk))
    await talk.person.say(f" /start  connect_{token}")
    assert talk.seen()[-1] == EN.question.format(email="t***@example.com")


async def test_connect_links_the_account_lets_it_in_and_tells_the_admin(
    talk: Conversation,
) -> None:
    user_id = await _email_account(talk)
    await talk.person.say(f"/start connect_{await _connect_link(talk, user_id)}")
    await talk.person.tap(last_buttons(talk.session)[0])
    assert await _account(talk, user_id) == (PERSON_ID, "approved")
    assert EN.connected in talk.seen()
    assert any(str(user_id) in notice for notice in talk.admin_saw())


async def test_not_me_links_nothing(talk: Conversation) -> None:
    user_id = await _email_account(talk)
    await talk.person.say(f"/start connect_{await _connect_link(talk, user_id)}")
    await talk.person.tap(last_buttons(talk.session)[1])
    assert await _account(talk, user_id) == (None, "pending")
    assert talk.seen()[-1] == EN.declined
    assert talk.admin_saw() == []


async def test_a_telegram_with_its_own_account_is_refused(talk: Conversation) -> None:
    await talk.agree_and_set_up()
    user_id = await _email_account(talk)
    await talk.person.say(f"/start connect_{await _connect_link(talk, user_id)}")
    assert talk.seen()[-1] == EN.has_account
    assert await _account(talk, user_id) == (None, "pending")


async def test_a_used_link_is_gone(talk: Conversation) -> None:
    user_id = await _email_account(talk)
    token = await _connect_link(talk, user_id)
    await talk.person.say(f"/start connect_{token}")
    await talk.person.tap(last_buttons(talk.session)[1])  # Not me: the token is spent
    await talk.person.say(f"/start connect_{token}")
    assert talk.seen()[-1] == EN.gone


async def test_a_telegram_listed_before_the_tap_is_refused_in_silence(talk: Conversation) -> None:
    """Blocked between opening the link and tapping Connect (D94): nothing is said, as to
    anyone blocked, and nothing is linked."""
    user_id = await _email_account(talk)
    await talk.person.say(f"/start connect_{await _connect_link(talk, user_id)}")
    await list_telegram_as_blocked(talk.databases, PERSON_ID)
    before = len(talk.seen())
    await talk.person.tap(last_buttons(talk.session)[0])
    assert talk.seen()[before:] == []
    assert await _account(talk, user_id) == (None, "pending")
    assert talk.admin_saw() == []
