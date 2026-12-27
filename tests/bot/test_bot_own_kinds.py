"""People's own asset kinds on Telegram (D61), as scripted conversations: ➕ in a holding
draft's 🏷️ list makes one from the next message and the draft takes it; it's offered in
🏷️ after that; its name in a message makes a holding of it; a name that exists, or a
fixed kind's, is not made twice; and with assets switched off meanwhile, the bot says so."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery
from sqlalchemy import delete, select

from ava.content.asset_tables import custom_holding_kinds, holdings
from bot.asset_lines import EN as ASSETS_EN
from bot.kind_lines import EN
from bot.replies import lines_for

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.holding_api import SAHAM, kinds_path

TELEGRAM_BUTTON_BYTES = 64


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        await conversation.person.say("/aset")
        await conversation.person.tap(_button(conversation, "aon:1:"))  # switch assets on
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _new_kind_for(talk: Conversation, text: str, name: str) -> None:
    """A holding draft, then 🏷️ → ➕ → the name."""
    await talk.person.say(text)
    await talk.person.tap(_button(talk, "hkinds:"))
    await talk.person.tap(_button(talk, "hnkind:"))
    await talk.person.say(name)


async def _kind_names(talk: Conversation) -> list[str]:
    async with talk.databases.owner.connect() as connection:
        return list((await connection.scalars(select(custom_holding_kinds.c.name))).all())


def _alerts(talk: Conversation) -> list[str]:
    return [str(sent.text) for sent in talk.session.sent if isinstance(sent, AnswerCallbackQuery)]


async def test_plus_makes_a_kind_from_the_next_message_and_the_draft_takes_it(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "deposito  BCA")
    said, card = talk.seen()[-2:]
    await talk.person.tap(_button(talk, "hsave:"))
    async with talk.databases.owner.connect() as connection:
        saved = (await connection.execute(select(holdings.c.kind, holdings.c.custom_kind_id))).one()
    assert said == EN.made.format(name="Deposito Bca")
    assert "Deposito Bca" in card
    assert saved.kind == "other" and saved.custom_kind_id is not None


async def test_a_made_kind_is_offered_in_the_next_drafts_list(talk: Conversation) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "deposito")
    await talk.person.say("tabungan bni 2jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    offered = last_buttons(talk.session)
    await talk.person.tap(_button(talk, "hokind:"))
    assert offered[-1].startswith("hnkind:")  # ➕ last
    assert "Deposito" in talk.seen()[-1]


async def test_a_kinds_name_in_a_message_makes_a_holding_of_it_once_it_is_made(
    talk: Conversation,
) -> None:
    await talk.person.say("saham bbca 10jt")  # no such kind yet: an entry, as before
    before = talk.seen()[-1]
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await talk.person.say("saham bbca 10jt")
    card = talk.seen()[-1]
    assert ASSETS_EN.save_question not in before
    assert ASSETS_EN.save_question in card and "Saham" in card


async def test_an_own_kind_named_like_a_category_phrase_makes_an_asset_card(
    talk: Conversation,
) -> None:
    """ "Jam tangan" is in the category lists, yet it's their kind of asset (bug 153)."""
    kind = {**SAHAM, "name": "Jam tangan"}
    made = await talk.client.call("POST", kinds_path(await talk.user_id()), body=kind)
    assert made.status_code == 201, made.text
    await talk.person.say("jam tangan 5jt")
    card = talk.seen()[-1]
    assert ASSETS_EN.save_question in card and "Jam Tangan" in card  # the kind, as Ava names it


async def test_a_name_the_person_has_gives_the_draft_that_kind(talk: Conversation) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "deposito")
    await _new_kind_for(talk, "tabungan bni 2jt", "DEPOSITO")
    said = talk.seen()[-2]
    assert said == EN.picked_existing.format(name="Deposito")
    assert await _kind_names(talk) == ["Deposito"]


async def test_a_fixed_kinds_name_is_not_made(talk: Conversation) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "emas")
    assert talk.seen()[-1] == EN.is_fixed
    assert await _kind_names(talk) == []


async def test_a_full_list_of_kinds_says_so(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Yosan runs in-process
    monkeypatch.setattr("ava.holdings.custom_holding_kinds.MAX_CUSTOM_KINDS", 1)
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await _new_kind_for(talk, "tabungan bni 2jt", "deposito")
    assert talk.seen()[-1] == EN.too_many
    assert await _kind_names(talk) == ["Saham"]


async def test_a_kind_of_ones_own_on_a_draft_in_grams_asks_for_the_amount_again(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await talk.person.say("emas 10 gram")
    await talk.person.tap(_button(talk, "hkinds:"))
    await talk.person.tap(_button(talk, "hokind:"))
    assert talk.seen()[-1] == ASSETS_EN.needs_amount
    assert not [data for data in last_buttons(talk.session) if data.startswith("hsave:")]


async def test_a_kind_deleted_before_its_button_is_tapped_is_said_not_to_fit(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await talk.person.say("tabungan bni 2jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    async with talk.databases.owner.begin() as connection:
        await connection.execute(delete(holdings))
        await connection.execute(delete(custom_holding_kinds))
    await talk.person.tap(_button(talk, "hokind:"))
    assert _alerts(talk)[-1] == EN.not_fitting


async def test_every_kind_button_fits_telegrams_limit(talk: Conversation) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "x" * 40)
    await talk.person.say("tabungan bni 2jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    buttons = last_buttons(talk.session)
    assert max(len(data.encode()) for data in buttons) <= TELEGRAM_BUTTON_BYTES


async def test_an_older_list_of_kinds_still_picks_the_kind_its_button_showed(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await _new_kind_for(talk, "tabungan bni 2jt", "kripto")
    await talk.person.say("tabungan bri 1jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    kripto = _button(talk, "hokind:")  # the first of [Kripto, Saham]
    await talk.person.tap(_button(talk, "hnkind:"))
    await talk.person.say("deposito")
    await talk.person.tap(_button(talk, "hkinds:"))  # the list again, with Deposito
    await talk.person.tap(kripto)
    assert "Kripto" in talk.seen()[-1]


async def test_a_forged_kind_button_with_a_negative_place_is_said_to_be_old(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await talk.person.say("tabungan bni 2jt")
    await talk.person.tap(_button(talk, "hkinds:"))
    draft_id = _button(talk, "hokind:").split(":")[1]
    await talk.person.tap(f"hokind:{draft_id}:-1")  # would pick from the end of the list
    assert _alerts(talk)[-1] == EN.gone


async def test_a_name_with_a_card_number_says_so_and_waits_for_another(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "kartu 4111111111111111")
    said = talk.seen()[-1]
    await talk.person.say("saham")
    assert said == lines_for(None).sensitive
    assert await _kind_names(talk) == ["Saham"]


async def test_a_name_the_person_has_for_the_other_side_says_so_and_waits(
    talk: Conversation,
) -> None:
    await _new_kind_for(talk, "tabungan 5jt", "saham")
    await _new_kind_for(talk, "hutang bca 3jt", "SAHAM")  # owed, and Saham is owned
    said = talk.seen()[-1]
    await talk.person.say("perangko")
    assert said == EN.taken_other_side
    assert sorted(await _kind_names(talk)) == ["Perangko", "Saham"]


async def test_a_new_kind_after_assets_are_switched_off_says_they_are_off(
    talk: Conversation,
) -> None:
    await talk.person.say("tabungan 5jt")
    kinds = _button(talk, "hkinds:")
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "hoff:"))  # switch off ...
    await talk.person.tap(_button(talk, "hoff:keep"))  # ... keeping the holdings
    await talk.person.tap(kinds)  # 🏷️ on the card from before
    await talk.person.tap(_button(talk, "hnkind:"))
    await talk.person.say("Deposito")
    assert talk.seen()[-1] == ASSETS_EN.assets_off
