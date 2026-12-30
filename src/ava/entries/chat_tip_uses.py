"""Which tips a person needs no longer, because they already use the thing (D152).

Read from what Ava stores anyway, never from what anyone wrote: requests and their channel,
attachments, taught words, entries' dates, the person's settings. Yosan keeps no "last seen
on the web" (its sessions are signed cookies, and a sign-in link's row goes once used), so
the web counts as used after a recorded web request lately (a draft, a save, a question)
or, for a WhatsApp-only person, a web sign-in they haven't been told of yet
(`users.signin_notice_due_at`, D117). Someone with Telegram who only reads the dashboard
leaves no trace and still gets the tip, at most twice.
"""

import uuid
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import Date, Select, cast, exists, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.sheet_tables import SheetStatus, sheet_connections
from ava.content.tables import attachments, category_words, ledger_entries, users
from ava.entries.chat_tip_kinds import ChatTip
from ava.holdings.worth_store import is_switched_on
from ava.metadata.tables import request_channels, request_routes, requests
from ava.metadata.vocabulary import (
    ChatChannel,
    Feature,
    OwnerKind,
    RequestKind,
    Route,
    TaughtBy,
)
from ava.request.owners import person_zone

# How far back a use counts: someone who asked a question in the last month knows they can.
RECENT_USE: Final = timedelta(days=30)
QUESTION_TIPS: Final = frozenset({ChatTip.THIS_MONTH, ChatTip.LEFT, ChatTip.BY_CATEGORY})


async def _has(connection: AsyncConnection, query: Select[uuid.UUID]) -> bool:
    return bool((await connection.execute(select(exists(query)))).scalar_one())


def _recent_request(user_id: uuid.UUID, since: datetime) -> Select[uuid.UUID]:
    return select(requests.c.request_id).where(
        requests.c.user_id == user_id, requests.c.started_at >= since
    )


async def _used_the_web(connection: AsyncConnection, user_id: uuid.UUID, since: datetime) -> bool:
    signed_in = select(users.c.user_id).where(
        users.c.user_id == user_id, users.c.signin_notice_due_at >= since
    )
    if await _has(connection, signed_in):
        return True
    on_the_web = _recent_request(user_id, since).join(
        request_channels, request_channels.c.request_id == requests.c.request_id
    )
    return await _has(connection, on_the_web.where(request_channels.c.channel == ChatChannel.WEB))


async def _asked_lately(connection: AsyncConnection, user_id: uuid.UUID, since: datetime) -> bool:
    asked = _recent_request(user_id, since).where(requests.c.kind == RequestKind.ASK)
    return await _has(connection, asked)


async def _asked_how_to_save(
    connection: AsyncConnection, user_id: uuid.UUID, since: datetime
) -> bool:
    """Whether code gave them saving tips lately: someone who asks other questions may still
    not know this one."""
    tips = _recent_request(user_id, since).join(
        request_routes, request_routes.c.request_id == requests.c.request_id
    )
    return await _has(connection, tips.where(request_routes.c.route == Route.SAVING_TIPS))


async def _questions_in_use(
    connection: AsyncConnection, user_id: uuid.UUID, since: datetime
) -> set[ChatTip]:
    used: set[ChatTip] = set()
    if await _asked_lately(connection, user_id, since):
        used |= QUESTION_TIPS
    if await _asked_how_to_save(connection, user_id, since):
        used.add(ChatTip.SAVING_TIPS)
    return used


async def _sent_a_photo(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    photos = select(attachments.c.attachment_id).where(
        attachments.c.owner_kind == OwnerKind.USER, attachments.c.owner_id == user_id
    )
    return await _has(connection, photos)


async def _changed_a_category(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    taught = select(category_words.c.owner_id).where(
        category_words.c.owner_kind == OwnerKind.USER,
        category_words.c.owner_id == user_id,
        category_words.c.taught_by == TaughtBy.CORRECTION,
    )
    return await _has(connection, taught)


async def _dated_another_day(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    # An entry for a day before it was saved: "kemarin kopi", or a date typed in. The save's
    # day is the person's own: in UTC, west of it a same-day entry looked earlier.
    zone = (await person_zone(connection, user_id)).key
    saved_on = cast(func.timezone(zone, ledger_entries.c.saved_at), Date)
    earlier = select(ledger_entries.c.entry_id).where(
        ledger_entries.c.user_id == user_id, ledger_entries.c.occurred_on < saved_on
    )
    return await _has(connection, earlier)


async def _summary_on(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    found = await connection.execute(
        select(users.c.summary_enabled).where(users.c.user_id == user_id)
    )
    return bool(found.scalar_one_or_none())


async def _sheet_connected(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    connected = select(sheet_connections.c.user_id).where(
        sheet_connections.c.user_id == user_id,
        sheet_connections.c.status == SheetStatus.CONNECTED,
    )
    return await _has(connection, connected)


async def tips_in_use(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> frozenset[ChatTip]:
    """The tips this person needs no longer. Help and reports leave no trace, so never."""
    since = now - RECENT_USE
    used: set[ChatTip] = set()
    if await _used_the_web(connection, user_id, since):
        used.add(ChatTip.WEB)
    used |= await _questions_in_use(connection, user_id, since)
    if await _dated_another_day(connection, user_id):
        used.add(ChatTip.ANOTHER_DAY)
    if await _sent_a_photo(connection, user_id):
        used.add(ChatTip.RECEIPT_PHOTO)
    if await _changed_a_category(connection, user_id):
        used.add(ChatTip.CHANGE_CATEGORY)
    if await _summary_on(connection, user_id):
        used.add(ChatTip.DAILY_SUMMARY)
    assets_on = await is_switched_on(connection, user_id, Feature.ASSETS)
    if assets_on:
        used.add(ChatTip.ASSETS)
    # The sheet needs assets on, so it waits for them, and is done once connected.
    if not assets_on or await _sheet_connected(connection, user_id):
        used.add(ChatTip.SHEET)
    return frozenset(used)
