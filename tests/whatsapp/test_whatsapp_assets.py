"""The "aset" word on WhatsApp (D51, D119): off by default, the notice before switching on,
the total, switching off, and the same open/closed switch as Telegram's. All data made up."""

import pytest
from sqlalchemy import select

from ava.content.asset_tables import feature_choices
from ava.metadata.vocabulary import Feature
from ava.notices.assets import NOTICE_VERSION
from ava.request.request_fields import MAX_MESSAGE_CHARS
from bot.asset_lines import EN, ID
from bot.holding_deletion_lines import deletion_lines_in
from whatsapp import asset_state
from whatsapp.help_lines import EN as HELP_EN
from whatsapp.settings import WhatsAppSettings

from ..conftest import Databases
from ..support.whatsapp_assets import (
    drafted_holdings,
    entry_draft_count,
    saved_holdings,
    someone_with_assets,
)
from ..support.whatsapp_fixtures import settings_environment
from ..support.whatsapp_talk import talk


async def _choices(databases: Databases) -> list[tuple[bool, str]]:
    """Every time assets were switched, and from where; the WhatsApp terms are kept apart."""
    choices = feature_choices.c
    query = select(choices.is_on, choices.channel).where(choices.feature == Feature.ASSETS)
    async with databases.owner.connect() as connection:
        rows = (await connection.execute(query.order_by(choices.chosen_at))).all()
    return [(row.is_on, row.channel) for row in rows]


async def test_aset_shows_the_notice_first_and_ya_switches_on(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        [notice] = await chat.say(lid, "aset")
        assert await _choices(databases) == []  # off until they say so
        switched = await chat.say(lid, "ya")
    assert "*yes*" in notice and "*cancel*" in notice
    assert switched == [EN.switched_on]
    assert await _choices(databases) == [(True, "whatsapp")]


async def test_batal_after_the_notice_leaves_assets_off(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        assert await chat.say(lid, "cancel") == [EN.not_now_reply]
    assert await _choices(databases) == []


async def test_a_late_ya_after_the_notice_switches_nothing_on(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        monkeypatch.setattr(asset_state, "ASSET_QUESTION_SECONDS", 0)  # its time is up
        await chat.say(lid, "ya")
    assert await _choices(databases) == []


async def test_an_entry_after_the_notice_is_an_entry_and_closes_the_question(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        await chat.say(lid, "aset")
        await chat.say(lid, "kopi 35rb")
        assert await entry_draft_count(databases, user_id) == 1
        [saved] = await chat.say(lid, "ya")  # the coffee; it no longer answers the notice
    assert "kopi" in saved
    assert await _choices(databases) == []


@pytest.mark.parametrize("between", ["pengaturan", "lapor", "a" * (MAX_MESSAGE_CHARS + 1)])
async def test_a_message_another_step_answers_closes_the_notices_question(
    databases: Databases, between: str
) -> None:
    async with talk(databases.app, is_assets_open=True, is_reports_on=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        for text in ("aset", between, "batal", "ya"):
            await chat.say(lid, text)
    assert await _choices(databases) == []


async def test_a_notice_that_changed_since_is_shown_again_not_agreed_to(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        [notice] = await chat.say(lid, "aset")
        monkeypatch.setattr("ava.api.assets.NOTICE_VERSION", NOTICE_VERSION + 1)
        assert await chat.say(lid, "ya") == [notice]
    assert await _choices(databases) == []


async def test_aset_mati_switches_off_and_keeps_the_holdings(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
        await chat.say(lid, "ya")
        [total] = await chat.say(lid, "aset")
        asked = await chat.say(lid, "assets off")
        off = await chat.say(lid, "1")
        off_again = await chat.say(lid, "assets off")
    assert "*assets off*" in total
    assert asked[0].startswith(deletion_lines_in("en").keep_or_delete)
    assert off == [deletion_lines_in("en").switched_off]
    assert off_again == [EN.assets_off]
    assert await _choices(databases) == [(True, "web"), (False, "whatsapp")]
    assert await saved_holdings(databases, user_id) == [("tabungan bca", "savings")]


@pytest.mark.parametrize("text", ["aset", "/aset", "aset mati"])
async def test_while_assets_are_closed_the_words_get_help(databases: Databases, text: str) -> None:
    async with talk(databases.app) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        [heard] = await chat.say(lid, text)
    assert heard.startswith(HELP_EN.heading)
    assert "*assets*" not in heard


async def test_help_names_the_words_once_assets_open(databases: Databases) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat)
        [heard] = await chat.say(lid, "help")
    assert "*assets*" in heard and "*assets off*" in heard


async def test_someone_whose_assets_are_on_keeps_them_while_assets_are_closed(
    databases: Databases,
) -> None:
    """As on Telegram, where a closed /aset doesn't stop a person already let in."""
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "tabungan bca 15jt")
    assert len(await drafted_holdings(databases, user_id)) == 1


@pytest.mark.parametrize(("value", "is_open"), [("true", True), ("false", False), (None, False)])
def test_whatsapp_reads_the_bots_own_switch(value: str | None, is_open: bool) -> None:
    environment = settings_environment()
    if value is not None:
        environment["BOT_ASSETS_OPEN"] = value
    assert WhatsAppSettings.model_validate(environment).checked().is_assets_open is is_open


async def test_the_total_of_nothing_says_how_to_start_in_their_language(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, language="id")
        [total] = await chat.say(lid, "aset")
    assert total.startswith(ID.nothing_yet) and "*aset mati*" in total
