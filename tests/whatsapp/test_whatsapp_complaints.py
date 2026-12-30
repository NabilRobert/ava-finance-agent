"""A complaint about Yosan on WhatsApp (D158): Ask's line that points to "lapor", plans on or
off, with no model, no rating line, and nothing sent for the person. What Yosan waits for
comes first, and a 👎 after the line rates nothing."""

import pytest
from sqlalchemy import select

from ava.ask.complaint_lines import complaint_line
from ava.ask.complaints import ComplaintKind
from ava.content.report_tables import reports
from ava.metadata.code_rules import CodeRule
from ava.metadata.tables import feedback
from ava.metadata.vocabulary import ChatChannel
from bot.report_lines import ID as REPORT_ID

from ..conftest import Databases
from ..support.plan_answer_lines import opening, shows_case
from ..support.rule_switching import switch_off
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import ANSWER, QUESTION, CountedModel


def _line(kind: ComplaintKind) -> str:
    return complaint_line(kind, "id", ChatChannel.WHATSAPP)


@pytest.mark.parametrize("is_paying", [False, True])
async def test_a_complaint_is_pointed_to_lapor_with_no_model_plans_on_or_off(
    databases: Databases, is_paying: bool
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(
        databases.app, counted.model(), is_reports_on=True, is_paying=is_paying
    ) as chat:
        assert (await chat.say(lid, "yosan error terus"))[-1] == _line("broken")
        assert (await chat.say(lid, "kok salah sih"))[-1] == _line("wrong")
        assert (await chat.say(lid, "yosan jelek"))[-1] == _line("unhappy")
    assert counted.calls == 0
    async with databases.owner.connect() as connection:
        assert (await connection.execute(select(reports.c.text))).all() == []  # only suggested


@pytest.mark.parametrize("is_paying", [False, True])
async def test_cant_open_the_website_gets_the_web_access_line_where_plans_apply(
    databases: Databases, is_paying: bool
) -> None:
    """Bug 258: the web-access line where plans apply, else the complaint line."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True, is_paying=is_paying) as chat:
        said = await chat.say(lid, "websitenya gak bisa dibuka")
        down = await chat.say(lid, "yosan down ya")
    is_web_line = shows_case("\n".join(said), "id", "web_access/find_page")
    assert (is_web_line, said[-1] == _line("broken")) == (is_paying, not is_paying)
    assert down[-1] == _line("broken")


async def test_with_its_rule_off_the_plan_reader_takes_it_as_before(databases: Databases) -> None:
    await switch_off(databases, CodeRule.COMPLAINT)
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True, is_paying=True) as chat:
        said = "\n".join(await chat.say(lid, "yosan error terus"))
    assert opening("id", "downtime/was_down") in said


async def test_a_thumb_after_the_line_rates_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model(), is_reports_on=True) as chat:
        assert ANSWER in (await chat.say(lid, QUESTION))[-1]
        await chat.say(lid, "jawabannya salah")
        await chat.say(lid, "👎")
    async with databases.owner.connect() as connection:
        assert (await connection.execute(select(feedback.c.rating))).all() == []


async def test_right_after_a_draft_card_it_says_how_to_fix_the_draft(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "kopi 35rb")
        assert (await chat.say(lid, "kok salah sih"))[-1] == _line("wrong")
        saved = await chat.say(lid, "ya")  # the draft waited
    assert "35" in saved[-1]


async def test_a_name_waited_for_takes_the_words_as_the_name(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "25rb")
        [card] = await chat.say(lid, "jawabannya salah")
    assert "jawabannya salah" in card.lower() and "lapor" not in card


async def test_a_report_being_written_takes_a_complaint_as_its_text(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_reports_on=True) as chat:
        await chat.say(lid, "lapor")
        await chat.say(lid, "1")
        shown = await chat.say(lid, "fotonya gagal terus")
    assert REPORT_ID.confirm.format(text="fotonya gagal terus") in shown[-1]


async def test_with_reports_off_a_complaint_goes_to_the_model_as_before(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        assert ANSWER in (await chat.say(lid, "jawabannya salah"))[-1]
