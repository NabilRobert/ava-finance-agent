"""A holding typed on WhatsApp while the person's assets are off (bug 134): "tabungan bca 15jt"
is told why with a fixed reply, never drafted as spending and never sent to Ask. Spending,
and buying gold (which could be spending), are drafted as before."""

import pytest
from sqlalchemy import func, select

from ava.content.tables import entry_drafts
from bot import replies
from whatsapp.lines import EN, ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid, photo_event
from ..support.whatsapp_people import connect_directly, connected_person, ready_person
from ..support.whatsapp_talk import talk


async def _draft_count(databases: Databases) -> int | None:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(entry_drafts))


@pytest.mark.parametrize(
    "text", ["tabungan bca 15jt", "emas 10 gram", "emas 10 gram 15jt", "deposito 50jt"]
)
async def test_while_assets_are_closed_a_holding_is_told_so_not_drafted(
    databases: Databases, text: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:  # its model fails: an Ask call would show
        heard = await chat.say(lid, text)
    assert heard == [ID.holding_not_on_whatsapp]
    assert await _draft_count(databases) == 0


async def test_a_photo_captioned_with_a_holding_is_told_so_too(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.send(photo_event(lid, "tabungan bca 15jt", "image/jpeg"))
    assert heard == [ID.holding_not_on_whatsapp]
    assert await _draft_count(databases) == 0


async def test_the_holding_line_is_in_the_persons_language(databases: Databases) -> None:
    user_id = await ready_person(databases.app, language="en")
    lid = new_lid()
    await connect_directly(databases.app, user_id, lid)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "savings 5000000")
    assert heard == [EN.holding_not_on_whatsapp]


async def test_once_assets_are_open_the_line_says_how_to_switch_them_on(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_assets_open=True) as chat:
        heard = await chat.say(lid, "tabungan bca 15jt")
    assert heard == [ID.holding_while_assets_off.format(assets="aset")]
    assert await _draft_count(databases) == 0


@pytest.mark.parametrize(
    "text",
    [
        "kopi 35rb",
        "beli emas 1jt",
        "bayar listrik 300rb",
        # A loan's instalment or a debt is spending, as in 1.0 (review of bug 134).
        "cicilan rumah 3jt",
        "kpr 5jt",
        "hutang budi 100rb",
    ],
)
async def test_spending_and_buying_gold_are_still_drafted(databases: Databases, text: str) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [reply] = await chat.say(lid, text)  # a card, or 1.0's "which amount?" for a debt
    assert ID.holding_not_on_whatsapp not in reply
    assert await _draft_count(databases) == 1


@pytest.mark.parametrize("text", ["lunch 15 usd", "coffee $5", "taxi 20 sgd", "rent 1200 sgd"])
async def test_a_price_in_another_currency_gets_rupiah_and_yen_only_as_in_1_0(
    databases: Databases, text: str
) -> None:
    """Review of bug 134: read_holding reads any currency word as a foreign-currency holding."""
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, text)
    assert heard == [replies.LINES["id"].foreign_currency]
