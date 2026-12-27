"""A holding card's buttons on Telegram (D55): a kind picked on a card whose draft was
already saved, a second ✅, a forged or double-tapped "which holding" button, the kinds
offered for the draft's side, and a card's or question's button after assets were switched
off. Each used to crash the handler, say the wrong thing or offer a wrong kind."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from bot.asset_lines import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.holding_fixtures import add_gold


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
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


async def test_a_second_tick_leaves_the_card_saying_saved(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    save = _button(talk, "hsave:")
    await talk.person.tap(save)
    await talk.person.tap(save)
    assert talk.seen()[-1].startswith(EN.saved)


async def test_a_forged_negative_holding_choice_picks_nothing(talk: Conversation) -> None:
    user_id = await talk.user_id()
    async with talk.databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await add_gold(connection, user_id, 1_000)
        await add_gold(connection, user_id, 2_000)
    await talk.person.say("emas 12 gram")
    first_choice = _button(talk, "hwhich:")
    await talk.person.tap(first_choice.removesuffix(":0") + ":-1")
    assert talk.seen()[-1] == EN.gone


async def test_a_double_tap_on_which_holding_keeps_the_card(talk: Conversation) -> None:
    user_id = await talk.user_id()
    async with talk.databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        await add_gold(connection, user_id, 1_000)
        await add_gold(connection, user_id, 2_000)
    await talk.person.say("emas 12 gram")
    first_choice = _button(talk, "hwhich:")
    await talk.person.tap(first_choice)
    save = _button(talk, "hsave:")
    await talk.person.tap(first_choice)  # the second of a double tap
    after_double_tap = talk.seen()[-1]
    await talk.person.tap(save)  # the draft is alive: the card's ✅ still saves it
    assert after_double_tap != EN.gone
    assert talk.seen()[-1].startswith(EN.saved)


async def test_the_kind_buttons_of_an_owned_draft_leave_out_loans(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    await talk.person.tap(_button(talk, "hkinds:"))  # 🏷️
    offered = [
        data.rsplit(":", 1)[1] for data in last_buttons(talk.session) if data.startswith("hkind:")
    ]
    assert "savings" in offered and "loan" not in offered


async def _switch_off_keeping_holdings(talk: Conversation) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "hoff:"))  # switch off ...
    await talk.person.tap(_button(talk, "hoff:keep"))  # ... keeping the holdings


async def test_a_tick_after_assets_are_switched_off_says_they_are_off(talk: Conversation) -> None:
    await talk.person.say("tabungan 5jt")
    save = _button(talk, "hsave:")
    await _switch_off_keeping_holdings(talk)
    await talk.person.tap(save)  # ✅ on the card from before
    assert talk.seen()[-1] == EN.assets_off


async def test_a_kind_picked_after_assets_are_switched_off_says_they_are_off(
    talk: Conversation,
) -> None:
    await talk.person.say("tabungan 5jt")
    await talk.person.tap(_button(talk, "hkinds:"))  # 🏷️
    savings = _button(talk, "hkind:")
    await _switch_off_keeping_holdings(talk)
    await talk.person.tap(savings)
    assert talk.seen()[-1] == EN.assets_off


async def test_holding_tapped_after_assets_are_switched_off_shows_the_notice(
    talk: Conversation,
) -> None:
    await talk.person.say("beli emas 2jt")
    holding = next(data for data in last_buttons(talk.session) if data.endswith(":1"))  # 🏦
    await _switch_off_keeping_holdings(talk)
    await talk.person.tap(holding)
    assert last_buttons(talk.session)[0].startswith("aonfor:")  # its Switch on (D119)
