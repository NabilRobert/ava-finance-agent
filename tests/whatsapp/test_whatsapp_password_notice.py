"""A WhatsApp-only person hears that their password changed with their next reply, and
"bukan saya" signs every browser out and removes the password (D92)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from bot.signin_lines import signin_lines_in
from whatsapp.lines import ID
from whatsapp.not_me_questions import NOT_ME_QUESTION_SECONDS, NotMeQuestions
from whatsapp.words import Word, shown

from ..conftest import Databases
from ..support.whatsapp_people import connected_person, set_status
from ..support.whatsapp_talk import talk

NOTHING_WAITING = ID.not_me_unasked.format(web="web")

TOLD = ID.sign_in_changed.format(not_me=shown(Word.NOT_ME, "id"))
# Stands in for a stored hash: only whether it's still there is checked.
KEPT_HASH = "stored"


async def _whatsapp_only_with_a_password(databases: Databases) -> tuple[uuid.UUID, str]:
    """Connected on WhatsApp alone, with an email and a password, and a change owed."""
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    now = datetime.now(UTC)
    async with databases.owner.begin() as connection:
        await connection.execute(
            account_emails.insert().values(
                user_id=user_id,
                email=f"{user_id.hex}@example.com",
                email_key=f"{user_id.hex}@example.com",
                verified_at=now,
                password_hash=KEPT_HASH,
                password_set_at=now,
            )
        )
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(password_notice_due_at=now)
        )
    return user_id, lid


async def _password_hash(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.owner.connect() as connection:
        query = select(account_emails.c.password_hash).where(account_emails.c.user_id == user_id)
        return await connection.scalar(query)


async def test_the_next_reply_tells_of_the_password_change_once(databases: Databases) -> None:
    _, lid = await _whatsapp_only_with_a_password(databases)
    async with talk(databases.app) as chat:
        first = await chat.say(lid, "kopi 35rb")
        second = await chat.say(lid, "teh 10rb")
    assert TOLD in first
    assert TOLD not in second


async def test_bukan_saya_after_the_notice_removes_the_password(databases: Databases) -> None:
    user_id, lid = await _whatsapp_only_with_a_password(databases)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        answer = await chat.say(lid, "bukan saya")
    assert answer == [signin_lines_in("id").reset_undone]
    assert await _password_hash(databases, user_id) is None


async def test_bukan_saya_before_seeing_the_notice_changes_nothing(
    databases: Databases,
) -> None:
    """Sent before the notice arrived, it can't be its answer: the notice comes with this
    reply, and only the next "bukan saya" answers it."""
    user_id, lid = await _whatsapp_only_with_a_password(databases)
    async with talk(databases.app) as chat:
        answer = await chat.say(lid, "bukan saya")
        kept = await _password_hash(databases, user_id)
        again = await chat.say(lid, "bukan saya")
    assert answer[-1] == TOLD  # after yesterday's summary
    assert NOTHING_WAITING not in answer  # under the notice it would deny it (bug 81)
    assert kept == KEPT_HASH
    assert again == [signin_lines_in("id").reset_undone]


async def test_a_blocked_person_hears_no_notice_and_keeps_the_password(
    databases: Databases,
) -> None:
    """Blocked means hearing nothing (D89), password notices included; the notice stays
    owed in case the block is lifted."""
    user_id, lid = await _whatsapp_only_with_a_password(databases)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app) as chat:
        heard = [await chat.say(lid, text) for text in ("kopi 35rb", "bukan saya")]
    assert heard == [[], []]
    assert await _password_hash(databases, user_id) == KEPT_HASH


async def test_bukan_saya_with_no_notice_owed_says_there_is_nothing_to_answer(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")  # yesterday's summary comes first
        answer = await chat.say(lid, "bukan saya")
    assert answer == [NOTHING_WAITING]


def test_a_notices_question_closes_after_a_day() -> None:
    now = [0.0]
    questions = NotMeQuestions(clock=lambda: now[0])
    questions.ask("person", "password")
    now[0] = NOT_ME_QUESTION_SECONDS + 1
    assert questions.open_kind("person") is None
