"""Assets on Telegram (D51, D55, D58), as a scripted conversation against a fake Telegram:
the notice and switch, a holding saved with ✅, /aset's total with the price credit, the
spending-or-holding question, and nothing changed for someone with assets off."""

from collections.abc import AsyncGenerator
from decimal import Decimal
from pathlib import Path

import pytest

from ava.content.asset_tables import holding_amounts, holdings
from ava.content.tables import ledger_entries
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.notices.assets import NOTICE_VERSION
from ava.request.request_fields import MAX_MESSAGE_CHARS
from bot.asset_lines import EN as ASSETS_EN
from bot.lines_id import ID

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.holding_fixtures import add_gold, add_price


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, assets_open=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _button(talk: Conversation, prefix: str) -> str:
    return next(data for data in last_buttons(talk.session) if data.startswith(prefix))


async def _switch_on(talk: Conversation) -> None:
    await talk.person.say("/aset")
    await talk.person.tap(_button(talk, "aon:1:"))  # "Switch assets on"


async def test_aset_shows_the_notice_and_switching_on_says_what_to_write(
    talk: Conversation,
) -> None:
    await talk.person.say("/aset")
    notice = talk.seen()[-1]
    await talk.person.tap(_button(talk, "aon:1:"))
    assert "SumoPod" in notice
    assert talk.seen()[-1] == ASSETS_EN.switched_on


async def test_aset_shows_notice_v2_and_its_switch_carries_that_version(
    talk: Conversation,
) -> None:
    await talk.person.say("/aset")
    notice = talk.seen()[-1]
    assert "show on the admin page like the rest of your chat" in notice
    assert _button(talk, "aon:1:") == f"aon:1:{NOTICE_VERSION}"


async def test_a_holding_is_saved_on_its_tick_and_aset_shows_its_worth(talk: Conversation) -> None:
    async with talk.databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))
    await _switch_on(talk)
    await talk.person.say("emas 10 gram")
    card = talk.seen()[-1]
    assert await talk.count(holdings) == 0  # nothing before the ✅
    await talk.person.tap(_button(talk, "hsave:"))
    await talk.person.say("/aset")
    worth = talk.seen()[-1]
    assert ASSETS_EN.save_question in card and "10 g" in card
    assert (await talk.count(holdings), await talk.count(holding_amounts)) == (1, 1)
    assert "Rp16.000.500" in worth and ASSETS_EN.price_credit in worth


async def test_aset_with_many_holdings_fits_one_telegram_message(talk: Conversation) -> None:
    await _switch_on(talk)
    user_id = await talk.user_id()
    async with talk.databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id), user_id)
        for _ in range(60):  # under the cap of 100 open holdings (AS26), none priced
            await add_gold(connection, user_id, 1_000)
    await talk.person.say("/aset")
    shown = talk.seen()[-1]
    assert len(shown.encode("utf-16-le")) // 2 <= MAX_MESSAGE_CHARS  # Telegram counts UTF-16


async def test_buying_gold_asks_spending_or_holding_and_spending_makes_an_entry(
    talk: Conversation,
) -> None:
    await _switch_on(talk)
    await talk.person.say("beli emas 2jt")
    assert talk.seen()[-1] == ASSETS_EN.spend_or_hold
    await talk.person.tap(next(data for data in last_buttons(talk.session) if data.endswith(":0")))
    await talk.person.tap(_button(talk, "save:"))  # the entry's own ✅
    assert (await talk.count(ledger_entries), await talk.count(holdings)) == (1, 0)


async def test_spending_tapped_on_spend_or_hold_answers_in_the_persons_language(
    talk: Conversation,
) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": "id"})
    await _switch_on(talk)
    await talk.person.say("beli emas 2jt")
    await talk.person.tap(_button(talk, "soh:"))  # 💸 spending
    assert ID.save_question in talk.seen()[-1], talk.seen()[-1]


async def test_with_assets_off_everyday_spending_with_a_holding_word_is_an_entry_as_before(
    talk: Conversation,
) -> None:
    await talk.person.say("cicilan rumah 3jt")
    assert not [data for data in last_buttons(talk.session) if data.startswith("hsave:")]
    assert await talk.count(holdings) == 0


async def test_aset_says_nothing_until_assets_open(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path) as closed:
        await closed.agree_and_set_up()
        before = len(closed.seen())
        await closed.person.say("/aset")
        assert len(closed.seen()) == before
