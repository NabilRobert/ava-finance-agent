"""Connecting a sheet on Telegram (A6a): the four steps with a fresh A1 code, the 30-minute
wait for the link, and its check, for `/sheet` (bot/sheet.py) and "Ganti sheet"
(bot/sheet_manage.py).

The wait takes only a message that looks like a link (it has `://` or names
docs.google.com). It lives in the person's state data, not as a state of its own: the
plain-text handler runs only with no state set (bot/handlers.py), so "kopi 35rb" sent
meanwhile is still an entry. For the same reason it isn't one of bot/typed_waits.py's
waits: a tap elsewhere doesn't end it, and what it keeps is what 🔁 needs after a refusal:
the link, and the code shown (Yosan keeps only its hash, but "type 7KQ4MX in A1" names it).
"""

from datetime import UTC, datetime, timedelta

from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.formatting import Text

from ava_client.sheet import Sheet
from bot.cell import sendable
from bot.people import BotContext
from bot.sheet_cards import problem_buttons, problem_text, steps_message
from bot.sheet_lines import SheetLines

LINK_WAIT = timedelta(minutes=30)  # as long as the A1 code lasts (src/ava/sheet/link.py)
LINK_MARKERS = ("://", "docs.google.com")


# The wait's keys in the person's state data: until when (ISO), the last link, the code.
UNTIL = "sheet_until"
LINK = "sheet_link"
CODE = "sheet_code"


async def start_steps(
    reply_to: Message, context: BotContext, state: FSMContext, user_id: str, lines: SheetLines
) -> None:
    """A fresh code and the four steps; then the link is waited for."""
    now = datetime.now(UTC)
    code = await Sheet(context.client).new_code(user_id)
    until = (now + LINK_WAIT).isoformat()
    await state.update_data({UNTIL: until, LINK: None, CODE: str(code["code"])})
    await reply_to.answer(**sendable(steps_message(code, lines, now)))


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
    await state.update_data({UNTIL: None, LINK: None, CODE: None})


async def check_link(
    reply_to: Message,
    context: BotContext,
    state: FSMContext,
    user_id: str,
    checked: tuple[str, SheetLines],
) -> None:
    """The link checked: connected (the wait ends), or the refusal with its 🔁 (the link is
    kept for it)."""
    link, lines = checked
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
    waiting = await state.get_data()
    code = str(answer.get("code") or waiting.get(CODE) or "")  # an expired one's comes new
    await state.update_data({LINK: link, CODE: code})
    address = str((await sheet.state(user_id)).get("address", ""))
    refusal = Text(problem_text({**answer, "code": code}, lines, address))
    markup = problem_buttons(str(answer["problem"]), lines)
    await reply_to.answer(reply_markup=markup, **sendable(refusal))
