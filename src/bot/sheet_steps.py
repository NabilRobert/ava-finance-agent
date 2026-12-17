"""Connecting a sheet on Telegram (A6a): the walkthrough's steps as they're asked for, the A1
code made when step 3 shows, the wait for the link and its check, for `/sheet`
(bot/sheet.py) and "Ganti sheet" (bot/sheet_manage.py). What each message says is
bot/sheet_walk.py's.

The wait takes only a message that looks like a link (it has `://` or names
docs.google.com), within 30 minutes of the last step shown. It lives in the person's state
data, not as a state of its own: the plain-text handler runs only with no state set
(bot/handlers.py), so "kopi 35rb" sent meanwhile is still an entry. For the same reason it
isn't one of bot/typed_waits.py's waits: a tap elsewhere doesn't end it, and what it keeps
is what a refusal and 🔁 need: the link, and the code shown with when it ends (Yosan keeps
only its hash, but "type 7KQ4MX in A1" names it).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, User

from ava_client.sheet import Sheet
from bot.cell import sendable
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


# The wait's keys in the person's state data: until when (ISO), the last link, the code
# shown and when it ends (ISO).
UNTIL = "sheet_until"
LINK = "sheet_link"
CODE = "sheet_code"
CODE_UNTIL = "sheet_code_until"


async def _open_wait(state: FSMContext) -> None:
    until = (datetime.now(UTC) + LINK_WAIT).isoformat()
    await state.update_data({UNTIL: until})


async def start_steps(reply_to: Message, state: FSMContext, who: User | None) -> None:
    """The walkthrough's intro; a link sent from here on is checked."""
    await state.update_data({LINK: None, CODE: None, CODE_UNTIL: None})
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
        if "code" not in code:  # the sheet was switched off meanwhile
            await reply_to.answer(sheet_lines_for(who).gone)
            return
        filled = await _keep_code(state, code)
    await _open_wait(state)
    lines = walk_lines_for(who)
    shown_step = step_message(step, lines, filled)
    await reply_to.answer(reply_markup=step_buttons(step, lines), **sendable(shown_step))


async def _keep_code(state: FSMContext, code: dict[str, Any]) -> Filled:
    """The code shown, kept for a refusal that shows it again."""
    expires_at = str(code["expires_at"])
    await state.update_data({CODE: str(code["code"]), CODE_UNTIL: expires_at})
    minutes = minutes_left(expires_at, datetime.now(UTC))
    return Filled(code=str(code["code"]), minutes=minutes)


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
    await state.update_data({UNTIL: None, LINK: None, CODE: None, CODE_UNTIL: None})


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
        found = await sheet.state(user_id)
        opener = InlineKeyboardButton(text=lines.open_button, url=str(found["connection"]["link"]))
        markup = InlineKeyboardMarkup(inline_keyboard=[[opener]])
        await reply_to.answer(lines.connected, reply_markup=markup)
        return
    if answer.get("status") != "problem":  # assets or the sheet switched off meanwhile
        await end_wait(state)
        await reply_to.answer(lines.gone)
        return
    await state.update_data({LINK: link})
    problem = str(answer["problem"])
    filled = await _refusal_filled(REFUSAL_STEP[problem], answer, (sheet, user_id), state)
    text, markup = refusal_message(problem, walk_lines_for(who), filled)
    await reply_to.answer(reply_markup=markup, **sendable(text))


async def _refusal_filled(
    step: int, answer: dict[str, Any], whose: tuple[Sheet, str], state: FSMContext
) -> Filled:
    """What the fixing step shows again: the address, or the code (an expired one's answer
    brings a new one)."""
    sheet, user_id = whose
    if step == 2:
        return Filled(address=str((await sheet.state(user_id)).get("address", "")))
    if step != 3:
        return Filled()
    if answer.get("code"):
        return await _keep_code(state, answer)
    kept = await state.get_data()
    if not kept.get(CODE) or not kept.get(CODE_UNTIL):
        return Filled()
    minutes = minutes_left(str(kept[CODE_UNTIL]), datetime.now(UTC))
    return Filled(code=str(kept[CODE]), minutes=minutes)
