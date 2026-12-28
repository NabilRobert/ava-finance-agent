"""Who decides what from Telegram buttons (src/bot/decisions.py, D78, D79): the admin's
Block and new-business buttons, and a business owner letting a joiner in."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import select

from ava.content.tables import businesses, memberships, pending_deletions, users
from ava.deletion.owners import BLOCK_GRACE
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.businesses import Joiner, create_business, create_invite, join_business
from bot import replies
from bot.decision_lines import EN
from bot.decisions import full_id, short_id

from ..conftest import Databases
from ..support.ava_client import add_person
from ..support.bot_conversation import PERSON_ID, Conversation, talk_to_bot
from ..support.fake_telegram import Person, last_buttons, texts_to

JOINER_ID = 5151
TELEGRAM_BUTTON_DATA_LIMIT = 64  # bytes, Telegram's cap on a button's callback data


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _person_status(talk: Conversation) -> str | None:
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.approval_status).where(users.c.telegram_user_id == PERSON_ID)
        )


async def _business_status(talk: Conversation, business_id: uuid.UUID) -> str | None:
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(
            select(businesses.c.approval_status).where(businesses.c.business_id == business_id)
        )


def test_a_short_id_reads_back_as_the_same_uuid() -> None:
    full = str(uuid.uuid4())
    assert (len(short_id(full)), full_id(short_id(full))) == (22, full)


def test_two_short_ids_fit_in_one_button() -> None:
    data = f"joiner:{short_id(str(uuid.uuid4()))}:{short_id(str(uuid.uuid4()))}:1"
    assert len(data.encode()) <= TELEGRAM_BUTTON_DATA_LIMIT


async def test_the_newcomer_notice_carries_block_and_blocking_shuts_the_account(
    talk: Conversation,
) -> None:
    [block] = _admin_buttons(talk)
    await talk.admin.tap(block)
    assert await _person_status(talk) == "declined"
    assert talk.admin_saw()[-1].startswith("Blocked: the account is shut")


async def test_a_telegram_block_schedules_the_deletion_and_says_when(
    talk: Conversation,
) -> None:
    [block] = _admin_buttons(talk)
    await talk.admin.tap(block)
    async with talk.databases.owner.connect() as connection:
        due = await connection.scalar(
            select(pending_deletions.c.delete_after).where(
                pending_deletions.c.owner_id == await talk.user_id()
            )
        )
    assert due is not None
    assert abs(due - (datetime.now(UTC) + BLOCK_GRACE)) < timedelta(minutes=5)
    assert talk.admin_saw()[-1] == replies.blocked(due)


async def test_only_the_admin_can_block(talk: Conversation) -> None:
    [block] = _admin_buttons(talk)
    await talk.person.tap(block)
    assert await _person_status(talk) == "approved"


async def test_the_admin_approves_a_new_business_from_its_buttons(talk: Conversation) -> None:
    business_id = await _new_business(talk.databases, await talk.user_id())
    await talk.admin.tap(f"biz:{short_id(str(business_id))}:1")
    status = await _business_status(talk, business_id)
    assert (status, talk.admin_saw()[-1]) == ("approved", replies.BUSINESS_APPROVED)


async def test_the_owner_lets_a_joiner_in_from_the_notice(talk: Conversation) -> None:
    token = await _invite_from(talk)
    joiner = Person(talk.person.dispatcher, talk.person.bot, JOINER_ID, "Joiner")
    await joiner.say(f"/start join_{token}")
    await joiner.tap(last_buttons(talk.session)[0])  # accepts the agreement, then asks
    assert talk.seen()[-1] == EN.join_notice.format(name="Joiner", business="Warung")
    let_in = last_buttons(talk.session)[0]
    await talk.person.tap(let_in)
    assert talk.seen()[-1] == EN.let_in_done
    assert await _joiner_status(talk) == "approved"


async def test_someone_other_than_the_owner_cannot_let_a_joiner_in(talk: Conversation) -> None:
    token = await _invite_from(talk)
    joiner = Person(talk.person.dispatcher, talk.person.bot, JOINER_ID, "Joiner")
    await joiner.say(f"/start join_{token}")
    await joiner.tap(last_buttons(talk.session)[0])
    let_in = last_buttons(talk.session)[0]
    await joiner.tap(let_in)  # the joiner taps the owner's button data themselves
    assert await _joiner_status(talk) == "pending"
    assert EN.let_in_done not in texts_to(talk.session, JOINER_ID)


async def test_a_waiting_joiner_cannot_be_let_in_once_joining_is_closed(
    databases: Databases, tmp_path: Path
) -> None:
    """They asked before the start day was set; the owner taps Let in after (bug 180, D131).
    The owner hears why, and the buttons stay so they can still decline."""
    async with talk_to_bot(databases, tmp_path, is_paying=True) as talk:
        await talk.agree_and_set_up()
        owner_id = await talk.user_id()
        business_id = await _new_business(talk.databases, owner_id)
        await talk.admin.tap(f"biz:{short_id(str(business_id))}:1")
        joiner_id = await add_person(databases.app)
        now = datetime.now(UTC)
        async with databases.app.begin() as connection:  # as the join was before the start
            token = await create_invite(connection, owner_id, business_id, now)
            assert token is not None
            await join_business(connection, Joiner(joiner_id, "Sari", None), token, now)
        let_in = f"joiner:{short_id(str(business_id))}:{short_id(str(joiner_id))}:1"
        await talk.person.tap(let_in)
        toasts = [sent.text for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
        assert toasts[-1] == EN.joining_closed
        assert EN.let_in_done not in talk.seen()


def _admin_buttons(talk: Conversation) -> list[str]:
    """The block button under the admin's newcomer notice."""
    return [data for data in _all_buttons(talk) if data.startswith("block:")]


def _all_buttons(talk: Conversation) -> list[str]:
    found: list[str] = []
    for method in talk.session.sent:
        markup = getattr(method, "reply_markup", None)
        if not isinstance(markup, InlineKeyboardMarkup):
            continue
        for row in markup.inline_keyboard:
            found += [str(button.callback_data) for button in row]
    return found


async def _new_business(databases: Databases, owner_id: uuid.UUID) -> uuid.UUID:
    async with databases.app.begin() as connection:
        return await create_business(
            connection, owner_id, "Warung", datetime.now(UTC), ApprovalStatus.PENDING
        )


async def _invite_from(talk: Conversation) -> str:
    owner_id = await talk.user_id()
    business_id = await _new_business(talk.databases, owner_id)
    await talk.admin.tap(f"biz:{short_id(str(business_id))}:1")
    async with talk.databases.app.begin() as connection:
        token = await create_invite(connection, owner_id, business_id, datetime.now(UTC))
    assert token is not None
    return token


async def _joiner_status(talk: Conversation) -> str | None:
    async with talk.databases.owner.connect() as connection:
        return await connection.scalar(
            select(memberships.c.approval_status)
            .join(users, users.c.user_id == memberships.c.user_id)
            .where(users.c.telegram_user_id == JOINER_ID)
        )
