"""A complaint about Yosan on Telegram (D158): Ask's line that points to /lapor, plans on or
off, and nothing sent for the person; and "lapor" without the slash opens the report too."""

from pathlib import Path

import pytest

from ava.ask.complaint_lines import complaint_line
from ava.ask.complaints import ComplaintKind
from ava.content.report_tables import reports
from ava.content.tables import entry_drafts
from ava.metadata.code_rules import CodeRule
from ava.metadata.vocabulary import ChatChannel
from bot.report_lines import EN as REPORT_EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.plan_answer_lines import opening, shows_case
from ..support.rule_switching import switch_off


def _line(kind: ComplaintKind) -> str:
    return complaint_line(kind, "en", ChatChannel.TELEGRAM)


async def _start_writing(talk: Conversation) -> None:
    await talk.person.say("/lapor")
    is_bug = (data for data in last_buttons(talk.session) if data.startswith("rpk:bug"))
    await talk.person.tap(next(is_bug))


@pytest.mark.parametrize("is_paying", [False, True])
async def test_a_complaint_is_pointed_to_lapor_plans_on_or_off(
    databases: Databases, tmp_path: Path, is_paying: bool
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True, is_paying=is_paying) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("yosan is down")
        assert talk.seen()[-1] == _line("broken")
        await talk.person.say("the answer is wrong")
        assert talk.seen()[-1] == _line("wrong")


@pytest.mark.parametrize("is_paying", [False, True])
async def test_cant_open_the_website_gets_the_web_access_line_where_plans_apply(
    databases: Databases, tmp_path: Path, is_paying: bool
) -> None:
    """Bug 258: the web-access line where plans apply, else the complaint line."""
    async with talk_to_bot(databases, tmp_path, is_reports_on=True, is_paying=is_paying) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("the website won't open")
        said = talk.seen()[-1]
        await talk.person.say("yosan is down")
        assert talk.seen()[-1] == _line("broken")
    is_web_line = shows_case(said, "en", "web_access/find_page")
    assert (is_web_line, said == _line("broken")) == (is_paying, not is_paying)


async def test_with_its_rule_off_the_plan_reader_takes_it_as_before(
    databases: Databases, tmp_path: Path
) -> None:
    await switch_off(databases, CodeRule.COMPLAINT)
    async with talk_to_bot(databases, tmp_path, is_reports_on=True, is_paying=True) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("yosan is down")
        assert opening("en", "downtime/was_down") in talk.seen()[-1]


async def test_right_after_a_draft_card_it_says_how_to_fix_the_draft(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("coffee 35000")
        await talk.person.say("this is wrong")
        assert talk.seen()[-1] == _line("wrong")
        assert await talk.count(entry_drafts) == 1  # the draft waits as it was


async def test_a_report_being_written_takes_a_complaint_as_its_text(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as talk:
        await talk.agree_and_set_up()
        await _start_writing(talk)
        await talk.person.say("the app keeps crashing")
        assert talk.seen()[-1] == REPORT_EN.confirm.format(text="the app keeps crashing")


# With plans off, "can't open the website" has no plan line to get, so Ask would answer it.
@pytest.mark.parametrize(
    ("said", "is_paying"),
    [("the app is down", False), ("the app is down", True), ("websitenya gak bisa dibuka", False)],
)
async def test_a_complaint_while_a_report_waits_points_to_send_and_loses_nothing(
    databases: Databases, tmp_path: Path, said: str, is_paying: bool
) -> None:
    """/lapor, as the complaint line says, would drop the waiting report (bug 257)."""
    async with talk_to_bot(databases, tmp_path, is_reports_on=True, is_paying=is_paying) as talk:
        await talk.agree_and_set_up()
        await _start_writing(talk)
        await talk.person.say("the export button does nothing")
        await talk.person.say(said)
        assert talk.seen()[-1] == REPORT_EN.still_waiting
        send = (data for data in last_buttons(talk.session) if data.startswith("rps"))
        await talk.person.tap(next(send))
        assert talk.seen()[-1] == REPORT_EN.sent
        assert await talk.count(reports) == 1


async def test_with_reports_off_no_line_points_to_lapor(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("the answer is wrong")
        assert "/lapor" not in talk.seen()[-1]


@pytest.mark.parametrize("word", ["lapor", "Lapor!", "report"])
async def test_lapor_without_the_slash_opens_the_report(
    databases: Databases, tmp_path: Path, word: str
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as talk:
        await talk.agree_and_set_up()
        await talk.person.say(word)
        assert talk.seen()[-1] == REPORT_EN.ask_kind


async def test_lapor_typed_as_a_reports_text_is_the_text(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as talk:
        await talk.agree_and_set_up()
        await _start_writing(talk)
        await talk.person.say("lapor")
        assert talk.seen()[-1] == REPORT_EN.confirm.format(text="lapor")
