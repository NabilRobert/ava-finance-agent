"""A holding card whose draft the daily purge deleted after 7 days (D127): each button, and a
description typed for it, says the draft is gone and to write it again if it wasn't saved."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery

from ava.deletion.retention import DRAFT_RETENTION, purge_expired
from bot.asset_lines import ASSET_LINES, EN
from bot.language import Language

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _expire_drafts(talk: Conversation) -> None:
    week_later = datetime.now(UTC) + DRAFT_RETENTION + timedelta(hours=1)
    assert (await purge_expired(talk.databases.owner, week_later)).holding_drafts == 1


def _last_toast(talk: Conversation) -> str:
    """What the last tap's own answer said, over the chat rather than in it."""
    answers = [sent.text for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]
    return str(answers[-1])


@pytest.mark.parametrize(
    ("language", "write_again"),
    [("id", "tulis lagi"), ("en", "write it again"), ("ja", "もう一度")],
)
def test_the_gone_line_says_to_write_it_again(language: Language, write_again: str) -> None:
    assert write_again in ASSET_LINES[language].gone


async def test_save_on_an_expired_card_says_it_is_gone(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    save = _button(talk, "hsave:")
    await _expire_drafts(talk)
    await talk.person.tap(save)
    assert _last_toast(talk) == EN.gone


@pytest.mark.parametrize("button", ["hdrop:", "hkind:"])
async def test_a_button_of_an_expired_card_turns_the_card_into_gone(
    talk: Conversation, button: str
) -> None:
    await talk.person.say("tabungan 5jt")
    drop = _button(talk, "hdrop:")
    await talk.person.tap(_button(talk, "hkinds:"))  # 🏷️
    tapped = drop if button == "hdrop:" else _button(talk, button)
    await _expire_drafts(talk)
    await talk.person.tap(tapped)
    assert talk.seen()[-1] == EN.gone


async def test_an_own_kind_picked_on_an_expired_card_says_the_draft_is_gone(
    talk: Conversation,
) -> None:
    """It said "These buttons are old. Tap 🏷️ again", which never led anywhere."""
    await talk.person.say("tabungan 5jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    await talk.person.tap(_button(talk, "hnkind:"))  # ➕
    await talk.person.say("saham")
    await talk.person.tap(_button(talk, "hkinds:"))
    own_kind = _button(talk, "hokind:")
    await _expire_drafts(talk)
    await talk.person.tap(own_kind)
    assert _last_toast(talk) == EN.gone


async def test_a_description_for_an_expired_card_says_it_is_gone(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    await talk.person.tap(_button(talk, "hdesc:"))  # ✏️
    await _expire_drafts(talk)
    await talk.person.say("dana darurat")
    assert talk.seen()[-1] == EN.gone
