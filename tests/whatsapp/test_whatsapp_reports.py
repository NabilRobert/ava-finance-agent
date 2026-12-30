"""'lapor' on WhatsApp (D98), as chats: 1 or 2, the text, then "ya" keeps it with thanks;
"batal" keeps nothing; any other message closes the question and is answered as usual; a
card number is refused; and the admin's reply, fixed or in their own words (D159), comes
with the next message, once."""

import uuid

from sqlalchemy import select

from ava.content.report_tables import MAX_REPORT_CHARS, reports
from ava.metadata.vocabulary import ApprovalStatus
from bot.lines_id import ID as BOT_ID
from bot.report_lines import ID as REPORT_ID
from bot.report_lines import reply_notice
from whatsapp.chat_state import REPORT_QUESTION_SECONDS, ChatState, ReportQuestion
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.words import Word

from ..conftest import Databases
from ..support.ava_client import admin_headers
from ..support.whatsapp_people import connected_person, set_status
from ..support.whatsapp_talk import Talk, talk

REPORT = "Ringkasan harian datang terlambat"


async def _kept(databases: Databases) -> list[tuple[str, str, str]]:
    async with databases.owner.connect() as connection:
        rows = await connection.execute(select(reports.c.kind, reports.c.channel, reports.c.text))
        return [(row.kind, row.channel, row.text) for row in rows]


async def _write(chat: Talk, lid: str, number: str = "1", text: str = REPORT) -> list[str]:
    await chat.say(lid, "lapor")
    await chat.say(lid, number)
    return await chat.say(lid, text)


async def test_lapor_asks_which_kind_by_number(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        asked = await chat.say(lid, "lapor")
    assert asked[-1].startswith(REPORT_ID.ask_kind)


async def test_the_text_is_shown_back_and_ya_keeps_it_with_thanks(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        shown = await _write(chat, lid, "2")
        sent = await chat.say(lid, "ya")
    assert REPORT_ID.confirm.format(text=REPORT) in shown[-1]
    assert sent[-1] == REPORT_ID.sent
    assert await _kept(databases) == [("idea", "whatsapp", REPORT)]


async def test_batal_keeps_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await _write(chat, lid)
        dropped = await chat.say(lid, "batal")
    assert dropped[-1] == REPORT_ID.cancelled
    assert await _kept(databases) == []


async def test_another_message_closes_the_question_and_is_answered_as_usual(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "lapor")
        entry = await chat.say(lid, "kopi 35rb")
        later = await chat.say(lid, "1")  # no question is open any more
    assert "kopi" in entry[-1].lower()
    assert not any(REPORT_ID.ask_bug.split(":")[0] in text for text in later)


async def test_only_ya_sends_it_and_another_message_is_answered_as_usual(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await _write(chat, lid)
        word = await chat.say(lid, "bantuan")  # another typed word
        entry = await chat.say(lid, "kopi 35rb")
    assert REPORT_ID.sent not in word + entry
    assert await _kept(databases) == []


async def test_a_text_past_the_limit_is_asked_for_again(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        too_long = await _write(chat, lid, text="a" * (MAX_REPORT_CHARS + 1))
        shown = await chat.say(lid, REPORT)
    assert too_long[-1] == REPORT_ID.too_long.format(limit=MAX_REPORT_CHARS)
    assert REPORT_ID.confirm.format(text=REPORT) in shown[-1]


async def test_a_card_number_is_refused_and_nothing_kept(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await _write(chat, lid, text="kartu 4111 1111 1111 1111 terpotong dua kali")
        refused = await chat.say(lid, "ya")
    assert refused[-1] == BOT_ID.sensitive
    assert await _kept(databases) == []


async def test_a_pending_person_can_t_start_a_report(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app, telegram_user_id=None)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    async with talk(databases.app, is_reports_on=True) as chat:
        answered = await chat.say(lid, "lapor")
    assert answered == [BOT_ID.still_waiting]


async def test_without_reports_on_lapor_gets_help_not_the_report_question(
    databases: Databases,
) -> None:
    """Not sent to Ask either, as it was before bug hunt 113: help, without the report row."""
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app) as chat:
        answered = await chat.say(lid, "lapor")
        helped = await chat.say(lid, "bantuan")
    assert not any(text.startswith(REPORT_ID.ask_kind) for text in answered)
    assert helped[-1] in answered and "*lapor*" not in helped[-1]


async def test_a_full_width_number_picks_the_kind(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "lapor")
        asked = await chat.say(lid, "\uff12")  # a full-width 2, as Japanese keyboards send
    assert asked[-1] == REPORT_ID.ask_idea.format(limit=MAX_REPORT_CHARS)


async def test_help_names_lapor_while_reports_are_on(databases: Databases) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        helped = await chat.say(lid, "bantuan")
    assert f"• *lapor* · */lapor*: {HELP_ID.describe[Word.REPORT]}" in helped[-1]


async def _answer_it(chat: Talk, databases: Databases, reply: str, typed: str | None = None) -> str:
    """Answers the one report, and its reference."""
    body = {"reply": reply} if typed is None else {"reply": reply, "reason": typed}
    async with databases.owner.connect() as connection:
        report_id = await connection.scalar(select(reports.c.report_id))
    answered = await chat.ava.post(
        f"/v1/admin/reports/{report_id}/reply", json=body, headers=admin_headers()
    )
    assert answered.status_code == 200, answered.text
    return str(answered.json()["reference"])


async def test_the_admin_s_fixed_reply_comes_first_with_the_next_message_once(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    async with talk(databases.app, is_reports_on=True) as chat:
        await _write(chat, lid)
        await chat.say(lid, "ya")
        reference = await _answer_it(chat, databases, "fixed")
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    told = reply_notice(REPORT_ID, reference, "bug", "fixed", None)
    assert first[0] == told
    assert told not in second


async def test_the_admin_s_own_words_come_as_typed_with_the_next_message_once(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app, telegram_user_id=None)
    typed = "Halo!\n\nSudah kami perbaiki, coba lagi ya."
    async with talk(databases.app, is_reports_on=True) as chat:
        await _write(chat, lid)
        await chat.say(lid, "ya")
        reference = await _answer_it(chat, databases, "custom", typed)
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    told = f"💬 Tentang laporan masalah darimu #{reference}:\n{typed}"
    assert first[0] == told
    assert told not in second


def test_a_report_question_closes_after_10_minutes() -> None:
    now = [1000.0]
    state = ChatState(clock=lambda: now[0])
    user_id = str(uuid.uuid4())
    state.ask_report(user_id, ReportQuestion("kind", now[0]))
    now[0] += REPORT_QUESTION_SECONDS
    assert state.take_report_question(user_id) is None
