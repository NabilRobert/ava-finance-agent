"""The admin's inbox (D98): newest first, filtered, counted; status and note; one reply that
fits the kind, fixed or in the admin's own words (D159), which closes the report unless it
asks for more detail; and the chat a reply would reach."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Row, select, update

from ava.content.report_tables import reports
from ava.content.tables import users
from ava.reports.inbox import (
    InboxFilter,
    ReplyRefusedError,
    ReplyTarget,
    ReportChange,
    answer_report,
    change_report,
    count_new,
    list_reports,
)
from ava.reports.notices import ToldOn
from ava.reports.sending import NewReport, send_report
from ava.reports.vocabulary import ReplyKey, ReportChannel, ReportKind, ReportStatus

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.whatsapp_people import connected_person, ready_person

NOW = datetime(2026, 12, 22, 9, tzinfo=UTC)
OWN_REPLY = "Halo!\nGrafiknya sudah muncul lagi, coba buka ulang ya."


async def _sent(
    databases: Databases, user_id: uuid.UUID, kind: ReportKind, at: datetime = NOW
) -> uuid.UUID:
    report = NewReport(user_id, kind, "Something to look at", ReportChannel.TELEGRAM, None)
    async with databases.app.begin() as connection:
        return (await send_report(connection, report, at, "dev")).report_id


async def _listed(databases: Databases, chosen: InboxFilter) -> list[uuid.UUID]:
    async with databases.app.connect() as connection:
        return [row.report_id for row in await list_reports(connection, chosen)]


async def _change(
    databases: Databases, report_id: uuid.UUID, change: ReportChange, now: datetime = NOW
) -> bool:
    async with databases.app.begin() as connection:
        return await change_report(connection, report_id, change, now)


async def _row(databases: Databases, report_id: uuid.UUID) -> Row[tuple[object, ...]]:
    async with databases.app.connect() as connection:
        return (
            await connection.execute(select(reports).where(reports.c.report_id == report_id))
        ).one()


async def _answer(
    databases: Databases, report_id: uuid.UUID, reply: ReplyKey, typed: str | None = None
) -> ReplyTarget:
    async with databases.app.begin() as connection:
        return await answer_report(connection, report_id, reply, NOW, typed)


async def _told_on(databases: Databases, user_id: uuid.UUID) -> ToldOn | None:
    """Where the inbox says a reply to this person's report would reach them."""
    await _sent(databases, user_id, ReportKind.BUG)
    async with databases.app.connect() as connection:
        [listed] = [
            row for row in await list_reports(connection, InboxFilter()) if row.user_id == user_id
        ]
    return listed.told_on


async def test_the_inbox_lists_newest_first_and_filters_by_kind_and_status(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    older_bug = await _sent(databases, user_id, ReportKind.BUG, NOW - timedelta(hours=2))
    idea = await _sent(databases, user_id, ReportKind.IDEA, NOW - timedelta(hours=1))
    newer_bug = await _sent(databases, user_id, ReportKind.BUG)
    await _change(databases, older_bug, ReportChange(status=ReportStatus.SEEN))
    assert await _listed(databases, InboxFilter()) == [newer_bug, idea, older_bug]
    assert await _listed(databases, InboxFilter(kind=ReportKind.BUG)) == [newer_bug, older_bug]
    assert await _listed(databases, InboxFilter(status=ReportStatus.SEEN)) == [older_bug]


async def test_the_badge_counts_only_new_reports(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    seen = await _sent(databases, user_id, ReportKind.BUG)
    await _sent(databases, user_id, ReportKind.IDEA)
    await _change(databases, seen, ReportChange(status=ReportStatus.SEEN))
    async with databases.app.connect() as connection:
        assert await count_new(connection) == 1


async def test_done_keeps_its_first_closing_date_and_reopening_clears_it(
    databases: Databases,
) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.BUG)
    await _change(databases, report_id, ReportChange(status=ReportStatus.DONE))
    later = NOW + timedelta(days=3)
    await _change(databases, report_id, ReportChange(status=ReportStatus.DONE), later)
    assert (await _row(databases, report_id)).closed_at == NOW
    await _change(databases, report_id, ReportChange(status=ReportStatus.SEEN), later)
    assert (await _row(databases, report_id)).closed_at is None


async def test_a_note_is_kept_and_an_empty_one_clears_it(databases: Databases) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.IDEA)
    await _change(databases, report_id, ReportChange(note="  ask about the sheet  "))
    assert (await _row(databases, report_id)).note == "ask about the sheet"
    await _change(databases, report_id, ReportChange(note=""))
    assert (await _row(databases, report_id)).note is None


async def test_changing_an_unknown_report_says_so(databases: Databases) -> None:
    assert not await _change(databases, uuid.uuid4(), ReportChange(status=ReportStatus.SEEN))


@pytest.mark.usefixtures("japanese_on")  # the saved Japanese is passed on (D154)
async def test_a_fixed_reply_closes_the_report_and_names_who_to_tell(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(telegram_user_id=4242, language="ja")
        )
    report_id = await _sent(databases, user_id, ReportKind.BUG)
    target = await _answer(databases, report_id, ReplyKey.FIXED)
    assert (target.telegram_user_id, target.language, target.reply) == (4242, "ja", ReplyKey.FIXED)
    row = await _row(databases, report_id)
    assert (row.status, row.closed_at, row.whatsapp_due) == ("done", NOW, False)


async def test_asking_for_more_detail_leaves_the_report_open_as_seen(
    databases: Databases,
) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.IDEA)
    await _answer(databases, report_id, ReplyKey.NEED_DETAIL)
    row = await _row(databases, report_id)
    assert (row.status, row.closed_at, row.reply) == ("seen", None, "need_detail")


@pytest.mark.parametrize(
    ("kind", "reply"),
    [(ReportKind.BUG, ReplyKey.PLANNED), (ReportKind.IDEA, ReplyKey.FIXED)],
)
async def test_a_reply_meant_for_the_other_kind_is_refused(
    databases: Databases, kind: ReportKind, reply: ReplyKey
) -> None:
    report_id = await _sent(databases, await add_person(databases.app), kind)
    with pytest.raises(ReplyRefusedError) as refused:
        await _answer(databases, report_id, reply)
    assert refused.value.problem == "reply_does_not_fit"


async def test_a_report_is_answered_only_once(databases: Databases) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.BUG)
    await _answer(databases, report_id, ReplyKey.NEED_DETAIL)
    with pytest.raises(ReplyRefusedError) as refused:
        await _answer(databases, report_id, ReplyKey.FIXED)
    assert refused.value.problem == "already_answered"


async def test_answering_an_unknown_report_is_refused(databases: Databases) -> None:
    with pytest.raises(ReplyRefusedError) as refused:
        await _answer(databases, uuid.uuid4(), ReplyKey.FIXED)
    assert refused.value.problem == "no_such_report"


@pytest.mark.parametrize("kind", [ReportKind.BUG, ReportKind.IDEA])
async def test_the_admin_s_own_words_answer_a_problem_or_an_idea_and_close_it(
    databases: Databases, kind: ReportKind
) -> None:
    report_id = await _sent(databases, await add_person(databases.app), kind)
    target = await _answer(databases, report_id, ReplyKey.CUSTOM, OWN_REPLY)
    assert (target.reply, target.reason) == (ReplyKey.CUSTOM, OWN_REPLY)
    row = await _row(databases, report_id)
    assert (row.status, row.closed_at, row.reason) == ("done", NOW, OWN_REPLY)


async def test_reopening_a_report_does_not_allow_a_second_reply(databases: Databases) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.BUG)
    await _answer(databases, report_id, ReplyKey.CUSTOM, OWN_REPLY)
    await _change(databases, report_id, ReportChange(status=ReportStatus.SEEN))
    with pytest.raises(ReplyRefusedError) as refused:
        await _answer(databases, report_id, ReplyKey.CUSTOM, "Satu lagi")
    assert refused.value.problem == "already_answered"
    assert (await _row(databases, report_id)).reason == OWN_REPLY


@pytest.mark.parametrize(
    ("typed", "problem"),
    [(None, "reason_needed"), ("Bayar ke 4111 1111 1111 1111 ya", "sensitive_number")],
)
async def test_an_own_reply_with_no_words_or_a_card_number_is_refused(
    databases: Databases, typed: str | None, problem: str
) -> None:
    report_id = await _sent(databases, await add_person(databases.app), ReportKind.IDEA)
    with pytest.raises(ReplyRefusedError) as refused:
        await _answer(databases, report_id, ReplyKey.CUSTOM, typed)
    assert refused.value.problem == problem
    assert (await _row(databases, report_id)).reply is None


async def test_the_inbox_says_which_chat_brings_the_reply(databases: Databases) -> None:
    """Telegram for someone with both, though the report came from WhatsApp (D159)."""
    with_both, _ = await connected_person(databases.app, telegram_user_id=4242)
    whatsapp_only, _ = await connected_person(databases.app, telegram_user_id=None)
    with_no_chat = await ready_person(databases.app, None, None)
    assert await _told_on(databases, with_both) == "telegram"
    assert await _told_on(databases, whatsapp_only) == "whatsapp"
    assert await _told_on(databases, with_no_chat) is None
