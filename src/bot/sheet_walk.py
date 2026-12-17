"""The connect walkthrough on Telegram (A6a): the same script as the web's
(web/src/lib/sheetWalk.ts), one message per step. The intro says what it takes and starts
step 1; steps 1 to 3 end with ✅ Sudah, which sends the next; step 4 waits for the link
(bot/sheet_steps.py). A refusal resends the step that fixes it with what went wrong on top,
and 🔁 checks the same link again once fixed.
"""

from dataclasses import dataclass

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.formatting import Bold, Code, Text

from bot.sheet_button_data import RecheckLink, WalkTo
from bot.sheet_lines import NEW_SHEET_URL
from bot.sheet_walk_lines import WalkLines

WALK_STEPS = 4
PAGE_KEYS = {1: "new", 2: "share", 3: "code", 4: "link"}
ADDRESS_LINE = 2  # step 2: Yosan's address follows its second line
CODE_LINE = 2  # step 3: the code follows its second line

# Where each refusal is fixed (the walkthrough spec's table; as REFUSAL_STEP on the web).
REFUSAL_STEP = {
    "cant_open": 2,
    "viewer_only": 2,
    "wrong_code": 3,
    "code_expired": 3,
    "not_empty": 1,
    "not_a_sheets_link": 4,
    "google_busy": 4,
    "too_many_tries": 4,
}
# 🔁 checks the same link again. Not for a sheet that isn't empty (a new one goes through
# every step), a link that isn't a sheet's (another is sent), or too many tries (only
# waiting helps).
RECHECKABLE = frozenset({"cant_open", "viewer_only", "wrong_code", "code_expired", "google_busy"})


@dataclass(frozen=True)
class Filled:
    """What a step shows beside its words: Yosan's address (step 2), the code (step 3)."""

    address: str = ""
    code: str = ""
    minutes: int = 0


def bold_marked(line: str) -> Text:
    """ "Tap **Share** at the top" → Tap, Share in bold, at the top."""
    parts: list[str | Bold] = []
    for index, text in enumerate(line.split("**")):
        if text:
            parts.append(Bold(text) if index % 2 == 1 else text)
    return Text(*parts)


def intro_message(lines: WalkLines) -> tuple[Text, InlineKeyboardMarkup]:
    plan = [f"{number}. {item}\n" for number, item in enumerate(lines.plan_items, start=1)]
    text = Text(
        Bold(lines.intro_title), "\n\n",
        lines.intro_text, "\n", lines.computer, "\n\n",
        lines.plan, "\n", *plan,
    )  # fmt: skip
    start = InlineKeyboardButton(text=lines.start_button, callback_data=WalkTo(step=1).pack())
    return text, InlineKeyboardMarkup(inline_keyboard=[[start]])


def _extra(step: int, line: int, filled: Filled, lines: WalkLines) -> list[str | Text | Code]:
    """The step's own control under a line: the address to paste, or the code to type."""
    if step == 2 and line == ADDRESS_LINE:
        return [Code(filled.address), "\n"]
    if step == 3 and line == CODE_LINE:
        return [Code(filled.code), "\n", lines.expires_in.format(n=filled.minutes), "\n"]
    return []


def step_message(step: int, lines: WalkLines, filled: Filled) -> Text:
    page = lines.pages[PAGE_KEYS[step]]
    parts: list[str | Text | Code] = [
        lines.step_of.format(n=step, total=WALK_STEPS), "\n", Bold(page.title), "\n\n",
    ]  # fmt: skip
    for number, line in enumerate(page.lines, start=1):
        parts += [f"{number}. ", bold_marked(line), "\n", *_extra(step, number, filled, lines)]
    if page.app:
        parts += ["\n", page.app]
    return Text(*parts)


def step_buttons(step: int, lines: WalkLines) -> InlineKeyboardMarkup | None:
    """Step 1 opens a new sheet; steps 1 to 3 go on with ✅; step 4 waits for the link."""
    rows: list[list[InlineKeyboardButton]] = []
    if step == 1:
        rows.append([InlineKeyboardButton(text=lines.new_sheet_button, url=NEW_SHEET_URL)])
    if step < WALK_STEPS:
        done = WalkTo(step=step + 1).pack()
        rows.append([InlineKeyboardButton(text=lines.done_button, callback_data=done)])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def refusal_message(
    problem: str, lines: WalkLines, filled: Filled
) -> tuple[Text, InlineKeyboardMarkup | None]:
    """What went wrong, over the step that fixes it, with 🔁 when checking again can help."""
    step = REFUSAL_STEP[problem]
    text = Text("⚠️ ", lines.refused[problem], "\n\n", step_message(step, lines, filled))
    if problem not in RECHECKABLE:
        return text, step_buttons(step, lines)
    recheck = InlineKeyboardButton(text=lines.recheck_button, callback_data=RecheckLink().pack())
    return text, InlineKeyboardMarkup(inline_keyboard=[[recheck]])
