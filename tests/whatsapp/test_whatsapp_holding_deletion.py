"""Switching assets off and deleting the holdings on WhatsApp (D57, D119): the typed steps,
every way out of them, and "undo", which Telegram's /undo shares."""

import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from ava.content.agreement_tables import agreement_acceptances
from ava.content.asset_tables import feature_choices, holding_deletions
from ava.deletion.owner_jobs import run_deletions
from ava.metadata.vocabulary import Feature
from ava_client.holdings import Holdings
from bot.holding_deletion_lines import DELETION_LINES
from bot.language import Language
from bot.lines_en import EN as BOT_EN
from whatsapp import asset_state
from whatsapp.asset_lines import WHATSAPP_ASSET_LINES

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.holding_fixtures import NoAlerts, deletion_due_in, owner_settings
from ..support.whatsapp_assets import add_two_golds, saved_holdings, someone_with_assets
from ..support.whatsapp_talk import Talk, talk

EN = DELETION_LINES["en"]
OWN = WHATSAPP_ASSET_LINES["en"]
# As a Japanese keyboard types it: each letter 0xFEE0 after its ASCII one.
FULL_WIDTH_DELETE = "".join(chr(ord(letter) + 0xFEE0) for letter in "DELETE")
UP_TO_THE_WORD = ("assets off", "2", "yes")


@dataclass
class Chat:
    databases: Databases
    talk: Talk
    user_id: uuid.UUID
    lid: str

    async def say(self, *texts: str) -> str:
        """The last reply after these messages, one after the other."""
        heard = [await self.talk.say(self.lid, text) for text in texts]
        return heard[-1][-1]

    async def is_deletion_waiting(self) -> bool:
        query = select(holding_deletions.c.user_id).where(
            holding_deletions.c.user_id == self.user_id, holding_deletions.c.deleted_at.is_(None)
        )
        async with self.databases.owner.connect() as connection:
            return await connection.scalar(query) is not None

    async def newest_choice(self) -> tuple[bool, str]:
        """Whether assets are on, and where that was chosen."""
        columns = feature_choices.c
        query = (
            select(columns.is_on, columns.channel)
            .where(columns.user_id == self.user_id, columns.feature == Feature.ASSETS)
            .order_by(columns.chosen_at.desc())
        )
        async with self.databases.owner.connect() as connection:
            row = (await connection.execute(query)).first()
        assert row is not None
        return row.is_on, row.channel


@pytest.fixture
async def chat(databases: Databases) -> AsyncGenerator[Chat]:
    """An English speaker with assets on and two holdings."""
    async with talk(databases.app, is_assets_open=True) as conversation:
        user_id, lid = await someone_with_assets(databases, conversation)
        await add_two_golds(databases, user_id)
        yield Chat(databases, conversation, user_id, lid)


async def test_the_typed_word_deletes_the_holdings_after_their_three_days(
    chat: Chat, tmp_path: Path
) -> None:
    explained = await chat.say("assets off", "2")
    warned = await chat.say("yes")
    asked = await chat.say("DELETE")
    choice = await chat.newest_choice()
    settings = owner_settings(chat.databases.owner, tmp_path)
    too_early = await run_deletions(settings, NoAlerts())
    await deletion_due_in(chat.databases.owner, chat.user_id, -timedelta(minutes=1))
    due = await run_deletions(settings, NoAlerts())
    assert "your 2 holdings" in explained and "“Export data”" in explained
    assert warned.startswith(EN.warning) and warned.endswith("type DELETE.")
    assert asked.startswith("Assets are off. Your holdings will be deleted on ")
    assert "Send *undo* before then" in asked
    assert choice == (False, "whatsapp")
    assert (too_early.holdings_deleted, due.holdings_deleted) == (0, 1)
    assert await saved_holdings(chat.databases, chat.user_id) == []


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize(
    ("language", "off", "yes", "word"),
    [("id", "aset mati", "ya", "hapus"), ("ja", "資産オフ", "はい", "削除"),
     ("en", "assets off", "yes", FULL_WIDTH_DELETE)],
)  # fmt: skip
async def test_the_steps_work_in_each_language(
    databases: Databases, language: Language, off: str, yes: str, word: str
) -> None:
    async with talk(databases.app, is_assets_open=True) as conversation:
        user_id, lid = await someone_with_assets(databases, conversation, language)
        await add_two_golds(databases, user_id)
        chat = Chat(databases, conversation, user_id, lid)
        await chat.say(off, "2", yes, word)
        assert await chat.is_deletion_waiting()


async def test_keeping_the_holdings_only_switches_assets_off(chat: Chat) -> None:
    assert await chat.say("assets off", "1") == EN.switched_off
    assert await chat.newest_choice() == (False, "whatsapp")
    assert not await chat.is_deletion_waiting()


@pytest.mark.parametrize("steps", [1, 2, 3])
async def test_cancel_at_any_step_changes_nothing(chat: Chat, steps: int) -> None:
    assert await chat.say(*UP_TO_THE_WORD[:steps], "cancel") == OWN.still_on
    assert (await chat.newest_choice())[0]
    assert not await chat.is_deletion_waiting()


async def test_a_wrong_word_deletes_nothing_and_closes_the_question(chat: Chat) -> None:
    assert await chat.say(*UP_TO_THE_WORD, "DELET") == EN.wrong_word.format(word=EN.word)
    await chat.say("DELETE")
    assert not await chat.is_deletion_waiting()


@pytest.mark.parametrize("other", ["kopi 35rb", "delete my data", "help"])
async def test_another_message_closes_the_question(chat: Chat, other: str) -> None:
    await chat.say("assets off", "2", other, "DELETE")
    assert not await chat.is_deletion_waiting()


async def test_deleting_everything_asked_at_the_last_step_closes_the_question(chat: Chat) -> None:
    await chat.say(*UP_TO_THE_WORD, "delete my data", "DELETE")
    assert not await chat.is_deletion_waiting()


async def test_the_word_typed_too_late_deletes_nothing(
    chat: Chat, monkeypatch: pytest.MonkeyPatch
) -> None:
    await chat.say(*UP_TO_THE_WORD)
    monkeypatch.setattr(asset_state, "ASSET_QUESTION_SECONDS", 0)
    await chat.say("DELETE")
    assert not await chat.is_deletion_waiting()


async def test_a_number_off_the_list_asks_again(chat: Chat) -> None:
    assert (await chat.say("assets off", "3")).startswith(EN.keep_or_delete)
    assert await chat.say("1") == EN.switched_off


async def test_with_no_holdings_there_is_nothing_to_delete(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as conversation:
        user_id, lid = await someone_with_assets(databases, conversation)
        chat = Chat(databases, conversation, user_id, lid)
        assert await chat.say("assets off", "2") == EN.nothing_to_delete
        assert not (await chat.newest_choice())[0]


async def test_undo_keeps_the_holdings_and_then_has_nothing_to_undo(chat: Chat) -> None:
    await chat.say(*UP_TO_THE_WORD, "DELETE")
    assert await chat.say("undo") == EN.undone
    assert not await chat.is_deletion_waiting()
    assert len(await saved_holdings(chat.databases, chat.user_id)) == 2
    assert await chat.say("undo") == BOT_EN.nothing_to_undo


async def _owe_the_agreement(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            delete(agreement_acceptances).where(agreement_acceptances.c.user_id == user_id)
        )


async def test_undo_from_someone_owing_the_agreement_shows_it_first(chat: Chat) -> None:
    """Never "nothing to undo" while a deletion waits."""
    await chat.say(*UP_TO_THE_WORD, "DELETE")
    await _owe_the_agreement(chat.databases, chat.user_id)
    assert "Reply *agree* to accept" in await chat.say("undo")
    assert await chat.is_deletion_waiting()
    await chat.say("agree")
    assert await chat.say("undo") == EN.undone


async def test_switching_assets_on_again_keeps_the_holdings(chat: Chat) -> None:
    await chat.say(*UP_TO_THE_WORD, "DELETE", "assets", "yes")
    assert not await chat.is_deletion_waiting()


@pytest.fixture
async def telegram(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    """Someone on Telegram whose holdings wait to be deleted."""
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        await Holdings(conversation.client).ask_deletion(str(await conversation.user_id()))
        yield conversation


async def test_telegrams_undo_keeps_the_holdings_too(telegram: Conversation) -> None:
    await telegram.person.say("/undo")
    undone = telegram.seen()[-1]
    await telegram.person.say("/undo")
    assert (undone, telegram.seen()[-1]) == (EN.undone, BOT_EN.nothing_to_undo)


async def test_telegrams_undo_shows_an_owed_agreement_first(telegram: Conversation) -> None:
    await _owe_the_agreement(telegram.databases, await telegram.user_id())
    await telegram.person.say("/undo")
    assert telegram.seen()[-1] != BOT_EN.nothing_to_undo
    assert last_buttons(telegram.session)[0].startswith("terms:")
