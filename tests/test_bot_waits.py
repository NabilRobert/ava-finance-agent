"""The bot's waits for a holding draft's next message (✏️ Keterangan, ➕ Jenis baru), when the
person moves on without answering: a later everyday message is an entry, as it would be
without the wait, and never the draft's description or a new kind's name."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.content.asset_tables import custom_holding_kinds
from ava.content.tables import entry_drafts
from tests.bot_conversation import Conversation, talk_to_bot
from tests.conftest import Databases
from tests.fake_telegram import last_buttons

SPENDING = "kopi 35rb"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_approve()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        await conversation.person.say("tabungan 5jt")
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _kind_names(talk: Conversation) -> list[str]:
    async with talk.databases.owner.connect() as connection:
        return list((await connection.scalars(select(custom_holding_kinds.c.name))).all())


async def test_after_pencil_then_save_the_next_message_is_an_entry(talk: Conversation) -> None:
    await talk.person.tap(_button(talk, "hdesc:"))  # ✏️, then not answered
    await talk.person.tap(_button(talk, "hsave:"))  # ✅ saves the holding instead
    await talk.person.say(SPENDING)
    assert await talk.count(entry_drafts) == 1


async def test_after_plus_then_a_fixed_kind_the_next_message_is_not_a_kind(
    talk: Conversation,
) -> None:
    await talk.person.tap(_button(talk, "hkinds:"))  # 🏷️
    await talk.person.tap(_button(talk, "hnkind:"))  # ➕, then not answered
    await talk.person.tap(_button(talk, "hkind:"))  # a fixed kind instead
    await talk.person.tap(_button(talk, "hsave:"))
    await talk.person.say(SPENDING)
    assert (await _kind_names(talk), await talk.count(entry_drafts)) == ([], 1)


async def test_after_pencil_then_a_command_the_next_message_is_an_entry(
    talk: Conversation,
) -> None:
    await talk.person.tap(_button(talk, "hdesc:"))  # ✏️, then not answered
    await talk.person.say("/aset")
    await talk.person.say(SPENDING)
    assert await talk.count(entry_drafts) == 1


async def test_after_pencil_then_an_entry_button_the_next_message_is_an_entry(
    talk: Conversation,
) -> None:
    pencil = _button(talk, "hdesc:")
    await talk.person.say("makan siang 50rb")  # a spending draft's card
    save_spending = _button(talk, "save:")
    await talk.person.tap(pencil)  # ✏️ on the holding card, then not answered
    await talk.person.tap(save_spending)  # ✅ on the spending instead (its draft is used up)
    await talk.person.say(SPENDING)
    assert await talk.count(entry_drafts) == 1
