"""A WhatsApp-only person hears of a web sign-in with their next reply, and "bukan saya"
signs every browser out (D117). With a password notice open too, the stronger one wins."""

import uuid
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from bot.signin_lines import signin_lines_in
from whatsapp.lines import LINES
from whatsapp.not_me_questions import NOT_ME_QUESTION_SECONDS, NotMeQuestions

from ..conftest import Databases
from ..support.whatsapp_fixtures import text_event
from ..support.whatsapp_people import add_email, connected_person, set_status
from ..support.whatsapp_talk import talk

ID = LINES["id"]
NOTHING_WAITING = ID.not_me_unasked.format(web="web")
SIGNED_IN_AT = datetime(2026, 12, 26, 7, 2, tzinfo=UTC)  # 14:02 in Jakarta
KEPT_HASH = "stored"  # stands in for a stored hash: only whether it's still there is checked
TOLD = ID.new_sign_in.format(time="26/12 14:02", not_me="bukan saya")
SIGNED_OUT = ID.signed_out_everywhere.format(web="web")
PASSWORD_REMOVED = signin_lines_in("id").reset_undone


async def _set(databases: Databases, user_id: uuid.UUID, **values: datetime | str | None) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(**values))


async def _signed_in_on_the_web(
    databases: Databases, telegram_user_id: int | None = None
) -> tuple[uuid.UUID, str]:
    """Connected on WhatsApp, with an email and a password, and a sign-in not told of yet."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=telegram_user_id)
    await add_email(databases.app, user_id, f"{user_id.hex}@example.com")
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(account_emails)
            .where(account_emails.c.user_id == user_id)
            .values(password_hash=KEPT_HASH, password_set_at=SIGNED_IN_AT)
        )
    await _set(databases, user_id, signin_notice_due_at=SIGNED_IN_AT, time_zone="Asia/Jakarta")
    return user_id, lid


async def _sessions_ended(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(users.c.sessions_valid_after).where(users.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def _has_password(databases: Databases, user_id: uuid.UUID) -> bool:
    query = select(account_emails.c.password_hash).where(account_emails.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return await connection.scalar(query) is not None


async def test_the_next_reply_tells_of_the_sign_in_once_with_its_local_time(
    databases: Databases,
) -> None:
    _, lid = await _signed_in_on_the_web(databases)
    async with talk(databases.app) as chat:
        first = await chat.say(lid, "kopi 35rb")
        second = await chat.say(lid, "teh 10rb")
    assert TOLD in first
    assert TOLD not in second


async def test_bukan_saya_signs_every_browser_out_and_keeps_the_password(
    databases: Databases,
) -> None:
    user_id, lid = await _signed_in_on_the_web(databases)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        assert not await _sessions_ended(databases, user_id)
        assert await chat.say(lid, "bukan saya") == [SIGNED_OUT]
        assert await chat.say(lid, "bukan saya") == [NOTHING_WAITING]  # answered once
    assert await _sessions_ended(databases, user_id)
    assert await _has_password(databases, user_id)


async def test_bukan_saya_that_brings_the_notice_does_not_answer_it(databases: Databases) -> None:
    user_id, lid = await _signed_in_on_the_web(databases)
    async with talk(databases.app) as chat:
        replies = await chat.say(lid, "bukan saya")
        assert not await _sessions_ended(databases, user_id)
        answered = await chat.say(lid, "bukan saya")
    assert replies[-1] == TOLD  # and no "nothing to answer" under it
    assert answered == [SIGNED_OUT]


@pytest.mark.parametrize("first_told", ["password_notice_due_at", "signin_notice_due_at"])
async def test_with_both_notices_open_bukan_saya_removes_the_password_too(
    databases: Databases, first_told: str
) -> None:
    """In either order: the reply names the stronger thing done, and nothing stays open."""
    user_id, lid = await _signed_in_on_the_web(databases)
    second_told = {"password_notice_due_at", "signin_notice_due_at"} - {first_told}
    await _set(databases, user_id, signin_notice_due_at=None)
    async with talk(databases.app) as chat:
        for column in (first_told, *second_told):
            await _set(databases, user_id, **{column: SIGNED_IN_AT})
            await chat.say(lid, "bantuan")
        assert await chat.say(lid, "bukan saya") == [PASSWORD_REMOVED]
        assert await chat.say(lid, "bukan saya") == [NOTHING_WAITING]
    assert await _sessions_ended(databases, user_id)
    assert not await _has_password(databases, user_id)


async def test_a_retry_after_ava_failed_still_answers_bukan_saya(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id, lid = await _signed_in_on_the_web(databases)
    event = text_event(lid, "bukan saya")

    async def _ava_is_down(*_: object) -> None:
        raise httpx.ConnectError("Ava is down")

    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        with monkeypatch.context() as patch:
            patch.setattr("ava_client.whatsapp.WhatsApp.end_sessions_after_not_me", _ava_is_down)
            assert (await chat.post(event)).status_code == 500  # so WAHA sends it again
        assert await chat.send(event) == [SIGNED_OUT]
    assert await _sessions_ended(databases, user_id)


async def test_someone_with_telegram_too_hears_nothing_here(databases: Databases) -> None:
    _, lid = await _signed_in_on_the_web(databases, telegram_user_id=4242)
    async with talk(databases.app) as chat:
        assert TOLD not in await chat.say(lid, "bantuan")


async def test_a_blocked_person_hears_nothing_and_answers_nothing(databases: Databases) -> None:
    user_id, lid = await _signed_in_on_the_web(databases)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app) as chat:
        assert [await chat.say(lid, text) for text in ("bantuan", "bukan saya")] == [[], []]
    assert not await _sessions_ended(databases, user_id)


async def test_a_paused_person_can_still_sign_every_browser_out(databases: Databases) -> None:
    """Ending sessions protects the account and records nothing, so a Freeze lets it by."""
    user_id, lid = await _signed_in_on_the_web(databases)
    await _set(databases, user_id, frozen_at=SIGNED_IN_AT, frozen_reason="asked")
    async with talk(databases.app) as chat:
        assert TOLD in await chat.say(lid, "kopi 35rb")
        assert await chat.say(lid, "bukan saya") == [SIGNED_OUT]


def test_a_run_out_password_question_leaves_only_the_sign_ins() -> None:
    now = [0.0]
    questions = NotMeQuestions(clock=lambda: now[0])
    questions.ask("person", "password")
    now[0] = 1.0
    questions.ask("person", "sign_in")
    now[0] = NOT_ME_QUESTION_SECONDS  # a day after the password's, a second less for the other
    assert questions.open_kind("person") == "sign_in"
