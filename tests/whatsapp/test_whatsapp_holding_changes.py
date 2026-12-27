"""Changing a holding's draft by typing (D119): its kind by number or name in any language,
one of the person's own, a new one made on "ya", its description, and a way out of each
question. All data made up."""

import uuid
from typing import Final

import pytest
from sqlalchemy import select

from ava.content.asset_tables import custom_holding_kinds, holdings
from bot.asset_lines import EN
from bot.kind_lines import KIND_LINES
from bot.replies import LINES
from whatsapp import asset_state
from whatsapp.asset_lines import EN as OWN_EN

from ..conftest import Databases
from ..support.holding_api import add_kind
from ..support.whatsapp_assets import entry_draft_count, saved_holdings, someone_with_assets
from ..support.whatsapp_talk import talk

NEEDS_KIND: Final = "aset BBCA 30jt"
CARD_NUMBER: Final = "4111 1111 1111 1111"  # the published test number


async def _own_kinds(databases: Databases, user_id: uuid.UUID) -> list[str]:
    query = select(custom_holding_kinds.c.name).where(custom_holding_kinds.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return list((await connection.scalars(query)).all())


async def _description(databases: Databases, user_id: uuid.UUID) -> str | None:
    query = select(holdings.c.description).where(holdings.c.user_id == user_id)
    async with databases.owner.connect() as connection:
        return (await connection.scalars(query)).one()


async def test_a_card_with_no_kind_lists_them_and_a_number_picks_one(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        [asked] = await chat.say(lid, NEEDS_KIND)
        assert EN.which_kind in asked and EN.kinds["loan"] not in asked  # nothing owned is one
        [refused] = await chat.say(lid, "ya")  # nothing to save without a kind
        assert EN.which_kind in refused
        number = next(line for line in asked.splitlines() if line.endswith(EN.kinds["property"]))
        [card] = await chat.say(lid, number.partition(".")[0])
        await chat.say(lid, "ya")
    assert EN.kinds["property"] in card
    assert await saved_holdings(databases, user_id) == [("BBCA", "property")]


@pytest.mark.parametrize("name", ["1 tabungan", "1 Savings", "1. 預金"])
async def test_a_kinds_name_is_read_in_any_language(databases: Databases, name: str) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "rumah 2m")
        await chat.say(lid, "ubah")
        await chat.say(lid, name)
        await chat.say(lid, "ya")
    assert await saved_holdings(databases, user_id) == [("rumah", "savings")]


async def test_one_of_their_own_kinds_is_on_the_list(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await add_kind(chat.ava, user_id, name="Kripto")
        [asked] = await chat.say(lid, NEEDS_KIND)
        [card] = await chat.say(lid, "kripto")
    assert ". Kripto" in asked and "Kripto" in card


async def test_an_own_kind_named_like_a_category_phrase_makes_an_asset_card(
    databases: Databases,
) -> None:
    """ "Sepeda" is in the category lists, yet it's their kind of asset (bug 153)."""
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await add_kind(chat.ava, user_id, name="Sepeda")
        [card] = await chat.say(lid, "sepeda 5jt")
    assert EN.save_question in card and "Sepeda" in card
    assert await entry_draft_count(databases, user_id) == 0


async def test_a_new_kind_is_offered_and_made_only_on_ya(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
        await chat.say(lid, "ubah")
        offered = await chat.say(lid, "1 Dana darurat")
        assert await _own_kinds(databases, user_id) == []
        [made, card] = await chat.say(lid, "ya")
        [saved] = await chat.say(lid, "ya")
    assert offered == [OWN_EN.offer_kind.format(name="Dana darurat", yes="yes")]
    assert await _own_kinds(databases, user_id) == ["Dana Darurat"]  # as every kind is written
    assert made == KIND_LINES["en"].made.format(name="Dana Darurat")
    assert "Dana Darurat" in card and saved.startswith(EN.saved)


async def test_batal_on_an_offered_kind_makes_nothing_and_keeps_the_card(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
        await chat.say(lid, "ubah")
        await chat.say(lid, "1 Dana darurat")
        [kept] = await chat.say(lid, "batal")
        await chat.say(lid, "ya")
    assert kept.startswith(OWN_EN.unchanged)
    assert await _own_kinds(databases, user_id) == []
    assert await saved_holdings(databases, user_id) == [("tabungan bca", "savings")]


async def test_a_loans_name_on_something_owned_makes_no_second_loan_kind(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
        await chat.say(lid, "ubah")
        await chat.say(lid, f"1 {EN.kinds['loan']}")
        assert await chat.say(lid, "ya") == [OWN_EN.not_this_side]
    assert await _own_kinds(databases, user_id) == []


async def test_a_description_is_added_and_a_card_number_in_one_is_refused(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "rumah 2m")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, f"2 kartu {CARD_NUMBER}") == [LINES["en"].sensitive]
        [card] = await chat.say(lid, "2 rumah di Bandung")  # the question is still open
        await chat.say(lid, "ya")
    assert "rumah di Bandung" in card
    assert await _description(databases, user_id) == "rumah di Bandung"


async def test_a_change_it_cannot_read_says_how_and_keeps_asking(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
        await chat.say(lid, "ubah")
        assert await chat.say(lid, "hmm") == [OWN_EN.change_not_read.format(cancel="cancel")]
        assert await chat.say(lid, "1 99") == [OWN_EN.off_list.format(number=99)]
        [card] = await chat.say(lid, "1 1")
    assert EN.save_question in card
    assert await entry_draft_count(databases, user_id) == 0


async def test_an_entry_while_the_kind_is_asked_is_not_lost(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, NEEDS_KIND)
        [card] = await chat.say(lid, "kopi 35rb")
    assert "kopi" in card and "BBCA" in card  # the line naming the holding it replaced
    assert await entry_draft_count(databases, user_id) == 1


async def test_after_its_time_a_number_no_longer_changes_the_kind(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "rumah 2m")
        await chat.say(lid, "ubah")
        monkeypatch.setattr(asset_state, "ASSET_QUESTION_SECONDS", 0)
        await chat.say(lid, "1 savings")
        monkeypatch.undo()
        async with databases.owner.connect() as connection:
            assert (await connection.scalars(select(holdings.c.kind))).all() == []
    assert await _own_kinds(databases, user_id) == []
