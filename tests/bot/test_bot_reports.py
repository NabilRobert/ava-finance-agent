"""/lapor on Telegram (D98), as scripted conversations: kind, text, then Send keeps it and
says thanks; Cancel keeps nothing; too long is asked for again; a card number is refused;
the sixth today is told to wait; a tap elsewhere ends the text wait; "cancel" typed drops
it at either step, and other text typed instead of Send is answered while the report keeps
waiting for Send (bug 135); and with REPORTS_ON off, /lapor isn't a command."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.report_tables import MAX_REPORT_CHARS, reports
from ava.reports.vocabulary import REPORTS_PER_DAY
from bot.lines_en import EN as LINES_EN
from bot.report_lines import EN
from bot.signin import NotMe

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

REPORT = "The total on /summary is one day late"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _write(talk: Conversation, text: str = REPORT, kind: str = "bug") -> None:
    await talk.person.say("/lapor")
    await talk.person.tap(_button(talk, f"rpk:{kind}"))
    await talk.person.say(text)


async def _kept(talk: Conversation) -> list[tuple[str, str, str]]:
    async with talk.databases.owner.connect() as connection:
        rows = await connection.execute(select(reports.c.kind, reports.c.channel, reports.c.text))
        return [(row.kind, row.channel, row.text) for row in rows]


async def test_lapor_asks_which_kind(talk: Conversation) -> None:
    await talk.person.say("/lapor")
    assert talk.seen()[-1] == EN.ask_kind


async def test_the_text_is_shown_back_and_send_keeps_it_with_thanks(talk: Conversation) -> None:
    await _write(talk, kind="idea")
    shown = talk.seen()[-1]
    await talk.person.tap(_button(talk, "rps"))
    assert shown == EN.confirm.format(text=REPORT)
    assert talk.seen()[-1] == EN.sent
    assert await _kept(talk) == [("idea", "telegram", REPORT)]


async def test_cancel_keeps_nothing(talk: Conversation) -> None:
    await _write(talk)
    await talk.person.tap(_button(talk, "rpd"))
    assert talk.seen()[-1] == EN.cancelled
    assert await _kept(talk) == []


async def test_a_second_send_tap_sends_nothing_more(talk: Conversation) -> None:
    await _write(talk)
    send = _button(talk, "rps")
    await talk.person.tap(send)
    await talk.person.tap(send)
    assert talk.seen()[-1] == EN.gone
    assert len(await _kept(talk)) == 1


async def test_a_text_past_the_limit_is_asked_for_again(talk: Conversation) -> None:
    await _write(talk, "a" * (MAX_REPORT_CHARS + 1))
    assert talk.seen()[-1] == EN.too_long.format(limit=MAX_REPORT_CHARS)
    await talk.person.say(REPORT)  # still waiting: this is the text
    assert talk.seen()[-1] == EN.confirm.format(text=REPORT)


async def test_a_card_number_is_refused_and_nothing_kept(talk: Conversation) -> None:
    await _write(talk, "charged twice on 4111 1111 1111 1111")
    await talk.person.tap(_button(talk, "rps"))
    assert talk.seen()[-1] == LINES_EN.sensitive
    assert await _kept(talk) == []


async def test_the_sixth_report_today_is_told_to_wait(talk: Conversation) -> None:
    for _ in range(REPORTS_PER_DAY):
        await _write(talk)
        await talk.person.tap(_button(talk, "rps"))
    await _write(talk)
    await talk.person.tap(_button(talk, "rps"))
    assert talk.seen()[-1] == EN.daily_limit.format(limit=REPORTS_PER_DAY)
    assert len(await _kept(talk)) == REPORTS_PER_DAY


async def test_a_tap_elsewhere_ends_the_wait_for_the_text(talk: Conversation) -> None:
    await talk.person.say("/lapor")
    await talk.person.tap(_button(talk, "rpk:bug"))
    await talk.person.tap(NotMe().pack())  # any other button
    await talk.person.say("kopi 35rb")  # now an entry, not a report
    assert talk.seen()[-1] != EN.confirm.format(text="kopi 35rb")
    assert await _kept(talk) == []


async def test_a_command_keeps_the_wait_for_the_text(talk: Conversation) -> None:
    await talk.person.say("/lapor")
    await talk.person.tap(_button(talk, "rpk:bug"))
    await talk.person.say("/help")
    await talk.person.say(REPORT)
    assert talk.seen()[-1] == EN.confirm.format(text=REPORT)


async def test_text_typed_instead_of_send_is_answered_and_send_still_sends(
    talk: Conversation,
) -> None:
    """Bug 135: it got no reply at all. Review: dropping the report left its Send button
    showing, and only a later tap said it was gone."""
    await _write(talk)
    send = _button(talk, "rps")
    before = len(talk.seen())
    await talk.person.say("coffee 35000")
    assert len(talk.seen()) == before + 1  # answered: a draft card for the coffee
    assert "35" in talk.seen()[-1] and talk.seen()[-1] != EN.confirm.format(text=REPORT)
    await talk.person.tap(send)  # the report waited
    assert await _kept(talk) == [("bug", "telegram", REPORT)]


async def test_the_help_word_instead_of_send_gets_help_and_send_still_sends(
    talk: Conversation,
) -> None:
    await _write(talk)
    send = _button(talk, "rps")
    await talk.person.say("help")
    assert talk.seen()[-1].startswith(LINES_EN.help_intro)
    await talk.person.tap(send)
    assert await _kept(talk) == [("bug", "telegram", REPORT)]


@pytest.mark.parametrize("is_text_written", [False, True])  # the text step, then Send's
async def test_cancel_typed_at_either_step_drops_the_report(
    talk: Conversation, is_text_written: bool
) -> None:
    await talk.person.say("/lapor")
    await talk.person.tap(_button(talk, "rpk:bug"))
    if is_text_written:
        await talk.person.say(REPORT)
    await talk.person.say("Cancel")
    assert talk.seen()[-1] == EN.cancelled
    await talk.person.say(REPORT)  # no longer a report's text
    assert talk.seen()[-1] != EN.confirm.format(text=REPORT)
    assert await _kept(talk) == []


async def test_without_reports_on_lapor_is_not_a_command(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/lapor")
        assert EN.ask_kind not in conversation.seen()
