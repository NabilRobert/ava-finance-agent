"""Connecting a sheet on Telegram (A6a): the walkthrough's steps as they're asked for, the A1
code made when step 3 shows, the wait for the link and its check, for `/sheet`
(bot/sheet.py) and "Ganti sheet" (bot/sheet_manage.py). What each message says is
bot/sheet_walk.py's.

The wait takes only a message that looks like a link (it has `://` or names
docs.google.com), within 30 minutes of the last step shown. It lives in the person's state
data, not as a state of its own: the plain-text handler runs only with no state set
(bot/handlers.py), so "kopi 35rb" sent meanwhile is still an entry. For the same reason it
isn't one of bot/typed_waits.py's waits: a tap elsewhere doesn't end it, and what it keeps
is what 🔁 needs: the link. A refusal about the code shows a fresh one (Yosan keeps only a
code's hash, and the live code may be one the web made since).
"""

from datetime import UTC, datetime, timedelta

from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava_client.sheet import Answered, Sheet, SheetCheckAnswer
from bot.cell import sendable
from bot.frozen import on_telegram, read_frozen
from bot.people import BotContext
from bot.sheet_cards import minutes_left
from bot.sheet_lines import sheet_lines_for
from bot.sheet_walk import (
    REFUSAL_STEP,
    Filled,
    intro_message,
    refusal_message,
    step_buttons,
    step_message,
)
from bot.sheet_walk_lines import walk_lines_for

LINK_WAIT = timedelta(minutes=30)  # as long as the A1 code lasts (src/ava/sheet/link.py)
LINK_MARKERS = ("://", "docs.google.com")


# The wait's keys in the person's state data: until when (ISO), and the last link.
UNTIL = "sheet_until"
LINK = "sheet_link"


async def _open_wait(state: FSMContext) -> None:
    until = (datetime.now(UTC) + LINK_WAIT).isoformat()
    await state.update_data({UNTIL: until})


async def start_steps(reply_to: Message, state: FSMContext, who: User | None) -> None:
    """The walkthrough's intro; a link sent from here on is checked."""
    await state.update_data({LINK: None})
    await _open_wait(state)
    text, buttons = intro_message(walk_lines_for(who))
    await reply_to.answer(reply_markup=buttons, **sendable(text))


async def show_step(
    reply_to: Message,
    context: BotContext,
    state: FSMContext,
    user_id: str,
    shown: tuple[int, User | None],
) -> None:
    """One step, after Mulai or ✅ Sudah. Step 3 makes the code, so its 30 minutes start
    when the person needs it."""
    step, who = shown
    sheet = Sheet(context.client)
    filled = Filled()
    if step == 2:
        filled = Filled(address=str((await sheet.state(user_id)).get("address", "")))
    elif step == 3:
        code = await sheet.new_code(user_id)
        if "code" not in code:  # the sheet was switched off meanwhile, or the account frozen
            await reply_to.answer(_refusal_line(code, who))
            return
        filled = _code_shown(code["code"], code["expires_at"])
    await _open_wait(state)
    lines = walk_lines_for(who)
    shown_step = step_message(step, lines, filled)
    await reply_to.answer(reply_markup=step_buttons(step, lines), **sendable(shown_step))


def _refusal_line(answer: Answered, who: User | None) -> str:
    """Why Yosan refused a step: the account frozen (D102), else the sheet is gone."""
    frozen = read_frozen(answer)
    return sheet_lines_for(who).gone if frozen is None else frozen.line(on_telegram(who))


def _code_shown(code: str, expires_at: str) -> Filled:
    minutes = minutes_left(expires_at, datetime.now(UTC))
    return Filled(code=code, minutes=minutes)


async def is_waiting_for_link(message: Message, state: FSMContext) -> bool:
    """Link-shaped text within the 30 minutes. Past them the wait ends, and the message goes
    on as any other would."""
    text = message.text or ""
    if not any(marker in text for marker in LINK_MARKERS):
        return False
    until = (await state.get_data()).get(UNTIL)
    if until is None:
        return False
    if datetime.fromisoformat(str(until)) < datetime.now(UTC):
        await end_wait(state)
        return False
    return True


async def end_wait(state: FSMContext) -> None:
    await state.update_data({UNTIL: None, LINK: None})


async def check_link(
    reply_to: Message,
    context: BotContext,
    state: FSMContext,
    user_id: str,
    checked: tuple[str, User | None],
) -> None:
    """The link checked: connected (the wait ends), or the step that fixes the refusal (the
    link is kept for 🔁)."""
    link, who = checked
    lines = sheet_lines_for(who)
    sheet = Sheet(context.client)
    answer = await sheet.check(user_id, link)
    if answer.get("status") == "connected":
        await end_wait(state)
        connection = (await sheet.state(user_id))["connection"]
        assert connection is not None  # it has just connected
        opener = InlineKeyboardButton(text=lines.open_button, url=str(connection["link"]))
        markup = InlineKeyboardMarkup(inline_keyboard=[[opener]])
        await reply_to.answer(lines.connected, reply_markup=markup)
        return
    if answer.get("status") != "problem":  # assets or the sheet off, or the account frozen
        await end_wait(state)
        await reply_to.answer(_refusal_line(answer, who))
        return
    await state.update_data({LINK: link})
    problem = str(answer.get("problem"))  # always there with a "problem" status
    filled = await _refusal_filled(REFUSAL_STEP[problem], answer, (sheet, user_id))
    text, markup = refusal_message(problem, walk_lines_for(who), filled)
    await reply_to.answer(reply_markup=markup, **sendable(text))


async def _refusal_filled(step: int, answer: SheetCheckAnswer, whose: tuple[Sheet, str]) -> Filled:
    """What the fixing step shows again: the address, or a code (an expired one's answer
    brings its replacement; after a wrong one, a fresh code is made)."""
    sheet, user_id = whose
    if step == 2:
        return Filled(address=str((await sheet.state(user_id)).get("address", "")))
    if step != 3:
        return Filled()
    if answer.get("code"):  # an expired code's answer brings its replacement, with its expiry
        return _code_shown(str(answer.get("code")), str(answer.get("expires_at")))
    code = await sheet.new_code(user_id)
    return _code_shown(code["code"], code["expires_at"]) if "code" in code else Filled()
