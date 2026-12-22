"""Who hears what on WhatsApp (D69, W6): questions answered, the web link, people not let in
yet, and the daily summary with a WhatsApp-only person's first message of the day."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.chat_tables import chat_messages
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from bot import replies
from bot.agreement import RENEWED
from tests.conftest import Databases
from tests.support.scripted_model import scripted_model
from tests.support.whatsapp_fixtures import WEB_URL
from tests.support.whatsapp_people import connected_person, set_status, spent_on
from tests.support.whatsapp_talk import talk
from whatsapp.lines import ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

ANSWER = "Bulan ini kopimu Rp 70.000."
QUESTION = "berapa pengeluaran kopi bulan ini?"


async def test_a_question_is_answered_and_kept_in_the_thread_as_whatsapp(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, scripted_model(None, lambda _: ANSWER)) as chat:
        [answered] = await chat.say(lid, QUESTION)
    async with databases.owner.connect() as connection:
        channels = set(await connection.scalars(select(chat_messages.c.channel)))
    assert ANSWER in answered
    assert channels == {"whatsapp"}


async def test_web_gives_the_same_one_time_link_as_telegram(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [link] = await chat.say(lid, "web")
    assert f"{WEB_URL}/#signin=" in link
    assert link.startswith(replies.LINES["id"].signin_link.split("{")[0])


async def test_web_for_someone_without_telegram_says_where_links_come_from(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "web")  # after yesterday's summary: their first message
    assert heard[-1] == ID.web_needs_telegram


async def test_someone_still_waiting_for_approval_hears_only_that(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "kopi 35rb") == [replies.LINES["id"].still_waiting]


async def test_someone_declined_hears_nothing(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    await set_status(databases.app, user_id, ApprovalStatus.DECLINED)
    async with talk(databases.app) as chat:
        assert await chat.say(lid, "kopi 35rb") == []


async def test_someone_owing_the_newest_agreement_is_shown_it_and_accepts_in_the_chat(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, has_accepted=False)
    async with talk(databases.app) as chat:
        [shown] = await chat.say(lid, "kopi 35rb")
        accepted = await chat.say(lid, "setuju")
        after = await chat.say(lid, "kopi 35rb")
    renewed = RENEWED["id"].format(version=CURRENT_VERSION)
    assert shown.startswith(f"*{renewed}*")
    assert "HUBUNGKAN" not in shown  # the choice to connect is for strangers
    assert accepted == [SIGN_UP_ID.accepted.format(version=CURRENT_VERSION)]
    assert chat.newcomers.told == []  # someone already in is no newcomer
    assert len(after) == 1 and "Rp" in after[0]  # the entry's draft, as for anyone let in


async def test_a_whatsapp_only_persons_first_message_brings_yesterday_once(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    yesterday = datetime.now(UTC).date() - timedelta(days=1)
    await spent_on(databases.owner, user_id, yesterday)
    async with talk(databases.app) as chat:
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    async with databases.app.connect() as connection:
        sent_for = await connection.scalar(
            select(users.c.summary_sent_for).where(users.c.user_id == user_id)
        )
    assert len(first) == 2 and len(second) == 1
    assert replies.LINES["id"].summary_yesterday in first[0]
    assert first[0].endswith(SIGN_UP_ID.summary_footer.format(summary_off="ringkasan mati"))
    assert sent_for == yesterday


async def test_someone_with_telegram_gets_no_summary_on_whatsapp(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    await spent_on(databases.owner, user_id, datetime.now(UTC).date() - timedelta(days=1))
    async with talk(databases.app) as chat:
        assert len(await chat.say(lid, "bantuan")) == 1
