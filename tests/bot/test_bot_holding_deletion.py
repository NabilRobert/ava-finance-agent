"""Switching assets off and deleting holdings on Telegram (D57), as scripted conversations: the
whole way from a holding to its deletion by the owner job, keeping the holdings, a wrong
word, and Undo."""

from collections.abc import AsyncGenerator
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ava.content.asset_tables import holding_amounts, holdings
from ava.deletion.owner_jobs import run_deletions
from ava_client.holdings import Holdings
from bot.asset_button_data import OffStep, SwitchOff
from bot.asset_lines import ID as ASSETS_ID
from bot.holding_deletion import send_due_reminders
from bot.holding_deletion_lines import EN
from tests.conftest import Databases
from tests.support.bot_conversation import Conversation, talk_to_bot
from tests.support.fake_telegram import last_buttons
from tests.support.holding_fixtures import add_price, deletion_due_in, owner_settings


class NoAlerts:
    def send(self, text: str) -> None:
        pass


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _tap(talk: Conversation, step: OffStep) -> None:
    await talk.person.tap(SwitchOff(step=step).pack())


async def _with_gold(talk: Conversation) -> None:
    """Assets on, and "emas 10 gram" saved with its ✅."""
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))
    await talk.person.say("emas 10 gram")
    await talk.person.tap(_button(talk, "hsave:"))


async def _up_to_the_word(talk: Conversation) -> None:
    """/aset, then switch off → delete → continue → delete them: steps 1 to 3."""
    await talk.person.say("/aset")
    for step in (OffStep.ASK, OffStep.DELETE, OffStep.CONTINUE, OffStep.SURE):
        await _tap(talk, step)


async def test_the_whole_way_from_a_holding_to_its_deletion(
    talk: Conversation, tmp_path: Path
) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": "id"})
    async with talk.databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))
    await _with_gold(talk)
    await talk.person.say("/aset")
    worth = talk.seen()[-1]
    await _tap(talk, OffStep.ASK)
    await _tap(talk, OffStep.DELETE)
    explained = talk.seen()[-1]
    await _tap(talk, OffStep.CONTINUE)
    await _tap(talk, OffStep.SURE)
    await talk.person.say("hapus")
    asked = talk.seen()[-1]
    user_id = await talk.user_id()
    await deletion_due_in(talk.databases.owner, user_id, timedelta(hours=20))
    reminded = await send_due_reminders(talk.person.bot, talk.client)
    reminder = talk.seen()[-1]
    await deletion_due_in(talk.databases.owner, user_id, -timedelta(minutes=1))
    run = await run_deletions(owner_settings(talk.databases.owner, tmp_path), NoAlerts())
    assert "Rp16.000.500" in worth and ASSETS_ID.price_credit in worth
    assert "1 asetmu" in explained and "Ekspor data" in explained
    assert asked.startswith("Aset mati. Asetmu akan dihapus pada ")
    assert (reminded, reminder.startswith("Besok, ")) == (1, True)
    assert run.holdings_deleted == 1
    assert (await talk.count(holdings), await talk.count(holding_amounts)) == (0, 0)


async def test_keeping_switches_assets_off_and_keeps_the_holdings(talk: Conversation) -> None:
    await _with_gold(talk)
    await talk.person.say("/aset")
    await _tap(talk, OffStep.ASK)
    await _tap(talk, OffStep.KEEP)
    switched_off = talk.seen()[-1]
    await talk.person.say("/aset")  # off: the notice again, not the total
    assert switched_off == EN.switched_off
    assert _button(talk, "aon:1:")
    assert await talk.count(holdings) == 1


async def test_a_wrong_word_deletes_nothing_and_asks_nothing(talk: Conversation) -> None:
    await _with_gold(talk)
    await _up_to_the_word(talk)
    await talk.person.say("yes")
    deletion = await Holdings(talk.client).deletion(str(await talk.user_id()))
    assert talk.seen()[-1] == EN.wrong_word.format(word=EN.word)
    assert deletion["delete_after"] is None


async def test_undo_cancels_the_deletion(talk: Conversation, tmp_path: Path) -> None:
    await _with_gold(talk)
    await _up_to_the_word(talk)
    await talk.person.say("DELETE")
    await _tap(talk, OffStep.UNDO)
    undone = talk.seen()[-1]
    await deletion_due_in(talk.databases.owner, await talk.user_id(), -timedelta(minutes=1))
    run = await run_deletions(owner_settings(talk.databases.owner, tmp_path), NoAlerts())
    assert undone == EN.undone
    assert (run.holdings_deleted, await talk.count(holdings)) == (0, 1)
