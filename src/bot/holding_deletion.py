"""Switching assets off on Telegram, and deleting the holdings in five steps (D57).

/aset's "Switch assets off" asks: keep the holdings, or delete them? Keeping switches off
at once. Deleting goes through the five steps, each with "Keep my holdings" to step back:

1. the explanation, with the person's own numbers and "download a copy first";
2. the warning;
3. typing HAPUS, DELETE or 削除 (a state waiting for their next message);
4. the date it happens, with Undo; assets are off from here;
5. a reminder the day before, with Undo, sent by `run_holding_reminders` beside polling.

Yosan keeps the deadline and deletes nothing itself: the owner job does, after the grace
(src/ava/holdings/deletion.py).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)

from ava_client import AvaClient
from ava_client.holding_types import HoldingDeletionResponse
from ava_client.holdings import Holdings
from bot import replies
from bot.approval import Tapped, approved_router
from bot.asset_button_data import OffStep, SwitchOff
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.holding_deletion_lines import (
    DeletionLines,
    deletion_lines_for,
    deletion_lines_in,
    is_deletion_word,
)
from bot.layout import day_label
from bot.lines import Lines
from bot.people import BotContext, approved_user

REMINDER_CHECK_SECONDS = 600  # reminders are a day ahead: every 10 minutes is plenty
log = logging.getLogger(__name__)


class Deleting(StatesGroup):
    word = State()  # waiting for the typed word (step 3)


def _buttons(*row: tuple[str, OffStep]) -> InlineKeyboardMarkup:
    """One row of buttons; the safe one goes first."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=text, callback_data=SwitchOff(step=step).pack())
            for text, step in row
        ]]
    )  # fmt: skip


def switch_off_buttons(lines: DeletionLines) -> InlineKeyboardMarkup:
    """Under /aset's total."""
    return _buttons((lines.switch_off_button, OffStep.ASK))


def undo_buttons(lines: DeletionLines) -> InlineKeyboardMarkup:
    return _buttons((lines.undo_button, OffStep.UNDO))


def explanation(deletion: HoldingDeletionResponse, lines: DeletionLines, day_lines: Lines) -> str:
    """Step 1, with the person's own numbers."""
    return lines.explanation.format(
        count=deletion["count"],
        since=day_label(str(deletion["since"]), day_lines),
        date=day_label(str(deletion["would_delete_on"]), day_lines),
    )


async def _step_delete(tapped: Tapped, holdings: Holdings, who: User | None) -> None:
    lines = deletion_lines_for(who)
    deletion = await holdings.deletion(tapped.user_id)
    if not deletion["count"]:
        await holdings.switch_off(tapped.user_id)
        await tapped.shown.edit_text(lines.nothing_to_delete)
        return
    await tapped.shown.edit_text(
        explanation(deletion, lines, replies.lines_for(who)),
        reply_markup=_buttons(
            (lines.keep_button, OffStep.KEEP), (lines.continue_button, OffStep.CONTINUE)
        ),
    )


async def on_switch_off(
    callback: CallbackQuery,
    context: BotContext,
    state: FSMContext,
    callback_data: SwitchOff,
    tapped: Tapped,
) -> None:
    """Every step's button; each moves the same message on, so old steps can't be re-tapped."""
    lines = deletion_lines_for(callback.from_user)
    holdings = Holdings(context.client)
    step = callback_data.step
    await callback.answer()
    if step == OffStep.ASK:
        keep_or_delete = _buttons(
            (lines.keep_button, OffStep.KEEP), (lines.delete_button, OffStep.DELETE)
        )
        await tapped.shown.answer(lines.keep_or_delete, reply_markup=keep_or_delete)
    elif step == OffStep.KEEP:
        await state.clear()
        await holdings.switch_off(tapped.user_id)
        await tapped.shown.edit_text(lines.switched_off)
    elif step == OffStep.DELETE:
        await _step_delete(tapped, holdings, callback.from_user)
    elif step == OffStep.CONTINUE:
        sure = _buttons(
            (lines.keep_button, OffStep.KEEP), (lines.delete_anyway_button, OffStep.SURE)
        )
        await tapped.shown.edit_text(lines.warning, reply_markup=sure)
    elif step == OffStep.SURE:
        await state.set_state(Deleting.word)
        await tapped.shown.edit_text(lines.type_word.format(word=lines.word))
    else:
        undone = await holdings.undo_deletion(tapped.user_id)
        await tapped.shown.edit_text(lines.undone if undone else lines.too_late)


async def on_word(message: Message, context: BotContext, state: FSMContext, user_id: str) -> None:
    """Step 3's answer: the exact word asks for the deletion; anything else deletes nothing."""
    await state.clear()
    lines = deletion_lines_for(message.from_user)
    if not is_deletion_word(message.text or "", lines):
        await message.answer(lines.wrong_word.format(word=lines.word))
        return
    asked = await Holdings(context.client).ask_deletion(user_id)
    when = day_label(str(asked["delete_on"]), replies.lines_for(message.from_user))
    await message.answer(lines.will_delete.format(date=when), reply_markup=undo_buttons(lines))


async def undo_holdings_deletion(
    message: Message, who: User, context: BotContext, user_id: str
) -> None:
    """/undo when no deletion of the whole account waits: keeps the holdings (D119). Someone
    who has yet to accept the agreement is shown it, not told there is nothing to undo."""
    is_undone = await Holdings(context.client).undo_deletion(user_id)
    if is_undone is None:
        await approved_user(who, message, context)
        return
    nothing = replies.lines_for(who).nothing_to_undo
    await message.answer(deletion_lines_for(who).undone if is_undone else nothing)


async def send_due_reminders(bot: Bot, client: AvaClient) -> int:
    """Step 5 for everyone whose holdings go within a day; how many reached Telegram."""
    holdings = Holdings(client)
    delivered = 0
    for reminder in await holdings.due_reminders():
        lines = deletion_lines_in(reminder["language"])
        day_lines = replies.lines_in(reminder["language"])
        text = lines.reminder.format(date=day_label(str(reminder["delete_on"]), day_lines))
        sending = bot.send_message(
            reminder["telegram_user_id"], text, reply_markup=undo_buttons(lines)
        )
        outcome = await deliver(sending, "a holdings reminder")  # one failure can't stop the rest
        if outcome in ENDS_ROUND:
            break  # Telegram said to slow down, or refused the bot: nobody is marked
        if outcome == Delivery.LATER:
            continue
        if outcome == Delivery.SENT:
            delivered += 1
        await holdings.reminded(reminder["user_id"])
    return delivered


async def run_holding_reminders(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_due_reminders(bot, client)
        except Exception:
            log.exception("sending the holdings reminders failed; trying again later")
        await sleep(REMINDER_CHECK_SECONDS)


def holding_deletion_router() -> Router:
    """A fresh router each time: aiogram attaches a router to one dispatcher only."""
    approved = approved_router("approved holding deletion")
    approved.callback_query(SwitchOff.filter())(on_switch_off)
    approved.message(StateFilter(Deleting.word), F.text, ~F.text.startswith("/"))(on_word)
    return approved
