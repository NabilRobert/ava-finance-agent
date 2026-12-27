"""Two assets steps on Telegram that WhatsApp's build made right (D119): "aset" typed alone is
/aset, and "Switch on" under an old notice shows the new one instead of saying assets are on."""

from pathlib import Path

import pytest

from ava.notices.assets import NOTICE_VERSION
from bot.asset_lines import EN

from ..conftest import Databases
from ..support.bot_conversation import talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.mark.parametrize("text", ["aset", "Assets", "/aset"])
async def test_the_word_alone_opens_assets_as_the_command_does(
    databases: Databases, tmp_path: Path, text: str
) -> None:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as talk:
        await talk.agree_and_set_up()
        await talk.person.say(text)
        assert last_buttons(talk.session)[0].startswith("aon:1:")  # the notice's Switch on


async def test_switching_on_under_an_old_notice_shows_the_new_one(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as talk:
        await talk.agree_and_set_up()
        await talk.person.say("/aset")
        notice, switch_on = talk.seen()[-1], last_buttons(talk.session)[0]
        monkeypatch.setattr("ava.api.assets.NOTICE_VERSION", NOTICE_VERSION + 1)
        await talk.person.tap(switch_on)
        assert talk.seen()[-1] == notice
        await talk.person.tap(last_buttons(talk.session)[0])  # the new notice's own button
        assert talk.seen()[-1] == EN.switched_on
