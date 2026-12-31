"""A lost Google Sheet is told to a WhatsApp-only person with their next reply, once per loss
(D62, D120). Someone with Telegram is told there."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest

from ava.sheet.google import SheetsErrorKind
from ava.sheet.notices import lost_to_tell
from bot.lines_id import ID as BOT_ID
from whatsapp.sheet_lines import SHEET_LINES

from ..conftest import Databases
from ..support.ava_client import headers
from ..support.payments import STARTS_ON, switch_plans
from ..support.plans import move_join_day
from ..support.sheet_api_client import SHEET_ID
from ..support.sheet_fakes import EDITOR
from ..support.whatsapp_sheet import SheetChat, sheet_chat
from ..support.whatsapp_talk import talk

LOST = SHEET_LINES["id"].lost_not_found
LONG_UNPAID = datetime(2026, 10, 2, tzinfo=UTC)  # joined then, their free month is long over


@pytest.fixture
async def owner(databases: Databases) -> AsyncGenerator[SheetChat]:
    """Someone with only WhatsApp whose sheet Yosan has just lost."""
    async with sheet_chat(databases) as chat:
        await chat.connect_sheet()
        await chat.lose_sheet()
        yield chat


async def test_the_next_reply_brings_it_once(owner: SheetChat) -> None:
    first, second = await owner.say("bantuan"), await owner.say("bantuan")
    assert (LOST in first, LOST in second) == (True, False)


async def test_a_reply_that_could_not_be_sent_leaves_it_owed(owner: SheetChat) -> None:
    owner.chat.waha.is_down = True
    await owner.say("bantuan")
    owner.chat.waha.is_down = False
    assert LOST in await owner.say("bantuan")


async def test_losing_it_again_is_told_again(owner: SheetChat) -> None:
    await owner.say("bantuan")
    owner.sheets.sheets[SHEET_ID].shared_as = EDITOR
    await owner.say("perbarui sheet")
    await owner.lose_sheet()
    assert LOST in await owner.say("bantuan")


async def test_a_retry_google_did_not_answer_leaves_the_next_loss_owed(owner: SheetChat) -> None:
    owner.sheets.fail_next(SheetsErrorKind.BUSY)
    await owner.say("perbarui sheet")  # tried and queued again, with the old loss told
    await owner.lose_sheet()
    assert LOST in await owner.say("bantuan")


async def test_a_receipt_for_an_older_loss_leaves_the_new_one_owed(owner: SheetChat) -> None:
    path = f"/v1/people/{owner.user_id}/whatsapp/notices"
    read = (await owner.chat.ava.get(path, headers=headers())).json()
    owner.sheets.sheets[SHEET_ID].shared_as = EDITOR
    await owner.say("perbarui sheet")
    await owner.lose_sheet()
    told = await owner.chat.ava.post(f"{path}/told", json=read["told"], headers=headers())
    assert told.is_success
    assert LOST in await owner.say("bantuan")


async def test_a_disconnected_sheet_is_no_longer_owed(owner: SheetChat) -> None:
    await owner.say("sheet mati")  # this reply tells it
    await owner.say("ya")
    assert LOST not in await owner.say("bantuan")


async def test_while_frozen_it_waits_until_they_are_unpaused(owner: SheetChat) -> None:
    await owner.set_frozen(True)
    paused = await owner.say("bantuan")
    await owner.set_frozen(False)
    assert (LOST in paused, LOST in await owner.say("bantuan")) == (False, True)


async def test_while_frozen_for_not_paying_it_waits_until_the_account_opens(
    databases: Databases, owner: SheetChat
) -> None:
    await move_join_day(databases, owner.user_id, LONG_UNPAID)
    assert owner.chat.ava_app is not None
    switch_plans(owner.chat.ava_app, is_on=True)
    unpaid = await owner.say("bantuan")
    await move_join_day(databases, owner.user_id, datetime.now(UTC))  # in their free month
    assert (LOST in unpaid, LOST in await owner.say("bantuan")) == (False, True)


async def test_while_assets_are_closed_it_waits_unmarked(
    databases: Databases, owner: SheetChat
) -> None:
    async with talk(databases.app) as closed:
        while_closed = await closed.say(owner.lid, "bantuan")
    assert (LOST in while_closed, LOST in await owner.say("bantuan")) == (False, True)


async def test_another_notice_told_while_assets_are_closed_does_not_mark_it(
    databases: Databases, owner: SheetChat
) -> None:
    await owner.set_frozen(True)
    await owner.say("bantuan")
    await owner.set_frozen(False)
    async with talk(databases.app) as closed:
        assert BOT_ID.unfrozen in await closed.say(owner.lid, "bantuan")
    assert LOST in await owner.say("bantuan")


async def test_someone_with_telegram_is_told_there_instead(databases: Databases) -> None:
    async with sheet_chat(databases, telegram_user_id=6565) as both:
        await both.connect_sheet()
        await both.lose_sheet()
        heard = await both.say("bantuan")
        async with databases.app.begin() as connection:
            for_the_bot = await lost_to_tell(connection, datetime.now(UTC), starts_on=None)
    assert LOST not in heard
    assert [loss.telegram_user_id for loss in for_the_bot] == [6565]


async def test_the_bot_tells_nobody_frozen_for_not_paying(databases: Databases) -> None:
    async with sheet_chat(databases, telegram_user_id=6565) as unpaid:
        await unpaid.connect_sheet()
        await unpaid.lose_sheet()
        await move_join_day(databases, unpaid.user_id, LONG_UNPAID)
        async with databases.app.begin() as connection:
            assert not await lost_to_tell(connection, datetime.now(UTC), starts_on=STARTS_ON)
