"""A holding card's buttons tapped out of turn on Telegram (D55): a kind picked on a card
whose draft was already saved, a second ✅, and a forged "which holding" button. Each used to
crash the handler or say the wrong thing."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from bot.asset_lines import EN
from tests.bot_conversation import Conversation, talk_to_bot
from tests.conftest import Databases
from tests.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_approve()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def test_a_kind_picked_on_a_card_already_saved_says_it_is_gone(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    save = _button(talk, "hsave:")
    await talk.person.tap(_button(talk, "hkinds:"))  # 🏷️
    savings = _button(talk, "hkind:")
    await talk.person.tap(save)
    await talk.person.tap(savings)
    assert talk.seen()[-1] == EN.gone
