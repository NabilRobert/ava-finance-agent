"""Assets are the same on Telegram and WhatsApp (D119): each message below goes to both
chats, and both must read it the same way, show the same card and refuse in the same words.
Only the way to answer differs: a button there, a typed word here. All data made up."""

import re
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from bot.asset_lines import EN
from bot.replies import LINES

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.whatsapp_assets import (
    DraftedHolding,
    add_two_golds,
    drafted_holdings,
    entry_draft_count,
    saved_holdings,
    someone_with_assets,
)
from ..support.whatsapp_fixtures import photo_event
from ..support.whatsapp_talk import Talk, talk

CARD_NUMBER: Final = "4111 1111 1111 1111"  # the published test number

# The message, and the holding both chats draft from it.
HOLDINGS: Final[list[tuple[str, DraftedHolding]]] = [
    ("tabungan bca 15jt", ("owned", "savings", "tabungan bca", "IDR", 15_000_000)),
    ("emas 10 gram", ("owned", "gold", "emas", "XAU", 10_000)),
    ("silver 100 gram", ("owned", "silver", "silver", "XAG", 100_000)),
    ("rumah 2m", ("owned", "property", "rumah", "IDR", 2_000_000_000)),
    ("hutang budi 100rb", ("owed", "loan", "hutang budi", "IDR", 100_000)),
    ("cicilan rumah 3jt", ("owed", "loan", "cicilan rumah", "IDR", 3_000_000)),
    ("kpr 5jt", ("owed", "loan", "kpr", "IDR", 5_000_000)),
    ("tabungan $500", ("owned", "savings", "tabungan", "USD", 50_000)),
    ("tabungan ¥50000", ("owned", "savings", "tabungan", "JPY", 50_000)),
    ("aset BBCA 30jt", ("owned", None, "BBCA", "IDR", 30_000_000)),
    ("aset mobil", ("owned", "vehicle", "mobil", "IDR", None)),
]
SPENDING: Final = ["kopi 35rb", "bensin motor 20rb", "bayar listrik 300rb"]


@dataclass
class BothChats:
    databases: Databases
    telegram: Conversation
    telegram_user: uuid.UUID
    whatsapp: Talk
    whatsapp_user: uuid.UUID
    lid: str

    async def say(self, text: str) -> tuple[str, str]:
        """What each chat answered last to the same message: Telegram, then WhatsApp."""
        await self.telegram.person.say(text)
        return self.telegram.seen()[-1], (await self.whatsapp.say(self.lid, text))[-1]

    async def answer(self, button: str, word: str) -> tuple[str, str]:
        """The same answer on each chat: the first button starting so, and the typed word."""
        buttons = last_buttons(self.telegram.session)
        await self.telegram.person.tap(next(b for b in buttons if b.startswith(button)))
        return self.telegram.seen()[-1], (await self.whatsapp.say(self.lid, word))[-1]


@pytest.fixture
async def chats(databases: Databases, tmp_path: Path) -> AsyncGenerator[BothChats]:
    """An English speaker on each chat, assets on for both."""
    async with (
        talk_to_bot(databases, tmp_path, assets_open=True) as telegram,
        talk(databases.app, is_assets_open=True) as whatsapp,
    ):
        await telegram.agree_and_set_up()
        await telegram.person.say("/aset")
        await telegram.person.tap(last_buttons(telegram.session)[0])
        whatsapp_user, lid = await someone_with_assets(databases, whatsapp)
        yield BothChats(databases, telegram, await telegram.user_id(), whatsapp, whatsapp_user, lid)


def _words(text: str) -> str:
    """A reply's words alone: no box drawing, formatting marks or line breaks, which are
    each chat's own."""
    return " ".join(re.sub(r"[*_`~│┃|─━┌┐└┘├┤┬┴┼╭╮╰╯·]", " ", text).split())


@pytest.mark.parametrize(("text", "holding"), HOLDINGS)
async def test_a_holding_is_read_the_same_on_both_chats(
    chats: BothChats, text: str, holding: DraftedHolding
) -> None:
    telegram_card, whatsapp_card = await chats.say(text)
    assert await drafted_holdings(chats.databases, chats.telegram_user) == [holding]
    assert await drafted_holdings(chats.databases, chats.whatsapp_user) == [holding]
    assert _words(whatsapp_card).startswith(_words(telegram_card))


@pytest.mark.parametrize("text", SPENDING)
async def test_spending_stays_spending_on_both_chats(chats: BothChats, text: str) -> None:
    await chats.say(text)
    for user_id in (chats.telegram_user, chats.whatsapp_user):
        assert await drafted_holdings(chats.databases, user_id) == []
        assert await entry_draft_count(chats.databases, user_id) == 1


@pytest.mark.parametrize("text", [f"tabungan bca {CARD_NUMBER}", f"aset {CARD_NUMBER} 5jt"])
async def test_a_card_number_is_refused_in_the_same_words(chats: BothChats, text: str) -> None:
    assert await chats.say(text) == (LINES["en"].sensitive, LINES["en"].sensitive)


async def test_buying_gold_asks_the_same_question_and_becomes_the_same_holding(
    chats: BothChats,
) -> None:
    telegram_asks, whatsapp_asks = await chats.say("beli emas 2jt")
    assert telegram_asks == EN.spend_or_hold and whatsapp_asks.startswith(EN.spend_or_hold)
    buttons = last_buttons(chats.telegram.session)
    await chats.telegram.person.tap(next(b for b in buttons if b.endswith(":1")))  # holding
    await chats.whatsapp.say(chats.lid, "2")
    telegram_draft = await drafted_holdings(chats.databases, chats.telegram_user)
    assert len(telegram_draft) == 1
    assert await drafted_holdings(chats.databases, chats.whatsapp_user) == telegram_draft


async def test_a_saved_holding_and_its_total_read_the_same(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    # Telegram's card is edited where it stands; the fake chat keeps only its new first line.
    telegram_saved, whatsapp_saved = await chats.answer("hsave:", "ya")
    assert telegram_saved.startswith(EN.saved) and whatsapp_saved.startswith(EN.saved)
    telegram_total, whatsapp_total = await chats.say("aset")
    assert "15.000.000" in telegram_total
    assert _words(whatsapp_total).startswith(_words(telegram_total))


async def test_dropping_a_holding_says_the_same(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    assert await chats.answer("hdrop:", "batal") == (EN.dropped, EN.dropped)


async def test_a_name_two_holdings_share_asks_which_on_both(chats: BothChats) -> None:
    for user_id in (chats.telegram_user, chats.whatsapp_user):
        await add_two_golds(chats.databases, user_id)
    telegram_asks, whatsapp_asks = await chats.say("emas 12 gram")
    assert telegram_asks == EN.which_holding and whatsapp_asks.startswith(EN.which_holding)
    telegram_card, whatsapp_card = await chats.answer("hwhich:", "1")
    assert _words(whatsapp_card).startswith(_words(telegram_card))


async def test_a_photo_captioned_with_a_holding_is_a_holding_on_both(chats: BothChats) -> None:
    await chats.telegram.person.send_photo("tabungan bca 15jt")
    heard = await chats.whatsapp.send(photo_event(chats.lid, "tabungan bca 15jt", "image/jpeg"))
    telegram_card, telegram_note = chats.telegram.seen()[-2:]
    assert [telegram_note, heard[-1]] == [EN.photo_not_kept, EN.photo_not_kept]
    assert _words(heard[0]).startswith(_words(telegram_card))
    for user_id in (chats.telegram_user, chats.whatsapp_user):
        assert await entry_draft_count(chats.databases, user_id) == 0


async def test_a_photo_of_bought_gold_is_a_receipt_on_both(chats: BothChats) -> None:
    await chats.telegram.person.send_photo("beli emas 2jt")
    await chats.whatsapp.send(photo_event(chats.lid, "beli emas 2jt", "image/jpeg"))
    for user_id in (chats.telegram_user, chats.whatsapp_user):
        assert await drafted_holdings(chats.databases, user_id) == []
        assert await entry_draft_count(chats.databases, user_id) == 1


async def test_a_kind_picked_and_saved_is_the_same_holding(chats: BothChats) -> None:
    await chats.say("aset BBCA 30jt")
    kinds = next(b for b in last_buttons(chats.telegram.session) if b.startswith("hkinds:"))
    await chats.telegram.person.tap(kinds)
    buttons = last_buttons(chats.telegram.session)
    await chats.telegram.person.tap(next(b for b in buttons if b.endswith(":savings")))
    await chats.whatsapp.say(chats.lid, "savings")
    await chats.answer("hsave:", "ya")
    for user_id in (chats.telegram_user, chats.whatsapp_user):
        assert await saved_holdings(chats.databases, user_id) == [("BBCA", "savings")]
