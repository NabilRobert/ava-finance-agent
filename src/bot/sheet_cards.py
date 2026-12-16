"""The Google Sheet's messages and buttons on Telegram (A6a): the steps with Yosan's address
and the A1 code in monospace (a tap copies them), each refusal, the connected sheet with its
buttons, and a lost one. The words are bot/sheet_lines.py's; this only lays them out.
"""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.formatting import Code, Text

from bot import replies
from bot.layout import day_label
from bot.sheet_button_data import (
    DisconnectSheet,
    RecheckLink,
    RefreshSheet,
    ReplaceSheet,
    RetrySheet,
    SheetLanguage,
    Step,
    SwitchSheet,
)
from bot.sheet_lines import NEW_SHEET_URL, SHEET_LANGUAGE_NAMES, SheetLines

# Refusals a 🔁 can fix from Google's side (the sharing, A1, or Google itself); the others
# need a new link or a wait, so they get no button.
RECHECKABLE = frozenset({"cant_open", "wrong_code", "viewer_only", "code_expired", "google_busy"})
SECONDS_PER_MINUTE = 60


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def switch_buttons(notice_version: int, lines: SheetLines) -> InlineKeyboardMarkup:
    on = SwitchSheet(is_on=True, notice_version=notice_version).pack()
    off = SwitchSheet(is_on=False, notice_version=notice_version).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[[_button(lines.switch_on, on), _button(lines.not_now, off)]]
    )


def minutes_left(expires_at: str, now: datetime) -> int:
    seconds = (datetime.fromisoformat(expires_at) - now).total_seconds()
    return max(1, round(seconds / SECONDS_PER_MINUTE))  # 29:59 left reads as 30


def steps_message(code: dict[str, Any], lines: SheetLines, now: datetime) -> Text:
    """The four steps; `code` is Yosan's answer for a new code (code, expires_at, address)."""
    minutes = minutes_left(str(code["expires_at"]), now)
    return Text(
        lines.steps_title, "\n\n",
        lines.step_new.format(url=NEW_SHEET_URL), "\n",
        lines.step_share, "\n", Code(str(code["address"])), "\n",
        lines.step_code.format(minutes=minutes), "\n", Code(str(code["code"])), "\n",
        lines.step_link, "\n\n",
        lines.only_empty,
    )  # fmt: skip


def problem_text(answer: dict[str, Any], lines: SheetLines, address: str) -> str:
    """A refusal in words; an expired code's answer carries the new code."""
    problem = str(answer["problem"])
    return lines.problems[problem].format(address=address, code=answer.get("code", ""))


def problem_buttons(problem: str, lines: SheetLines) -> InlineKeyboardMarkup | None:
    if problem not in RECHECKABLE:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[_button(lines.retry_button, RecheckLink().pack())]]
    )


def local_when(iso: str, time_zone: str, language: str) -> str:
    """'Sab, 14 Des 10:32' in the person's own time (D43)."""
    local = datetime.fromisoformat(iso).astimezone(ZoneInfo(time_zone))
    day_lines = replies.lines_in(language)
    return f"{day_label(local.date().isoformat(), day_lines)} {local:%H:%M}"


def connected_message(state: dict[str, Any], lines: SheetLines, language: str) -> Text:
    """The sheet's link and when it was last written; a paused sheet or Google failing for a
    day says so under it."""
    sheet = state["connection"]
    written = sheet.get("written_at")
    if written:
        when = lines.updated.format(when=local_when(written, state["time_zone"], language))
    else:
        when = lines.not_written_yet
    parts: list[Any] = [lines.sheet_at, "\n", str(sheet["link"]), "\n", when]
    if sheet["status"] == "paused":
        parts += ["\n\n", lines.paused]
    elif sheet.get("failing_since"):
        parts += ["\n\n", lines.google_down]
    return Text(*parts)


def connected_buttons(link: str, lines: SheetLines) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=lines.open_button, url=link)],
            [_button(lines.refresh_button, RefreshSheet().pack())],
            [_button(lines.language_button, SheetLanguage().pack())],
            [
                _button(lines.replace_button, ReplaceSheet(step=Step.ASK).pack()),
                _button(lines.disconnect_button, DisconnectSheet(step=Step.ASK).pack()),
            ],
        ]
    )


def lost_text(lost_reason: str | None, lines: SheetLines) -> str:
    return lines.lost_forbidden if lost_reason == "forbidden" else lines.lost_not_found


def lost_buttons(lines: SheetLines) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_button(lines.retry_button, RetrySheet().pack())],
            [
                _button(lines.replace_button, ReplaceSheet(step=Step.YES).pack()),
                _button(lines.disconnect_button, DisconnectSheet(step=Step.ASK).pack()),
            ],
        ]
    )


def language_buttons() -> InlineKeyboardMarkup:
    """Each sheet language named in itself."""
    row = [
        _button(name, SheetLanguage(language=code).pack())
        for code, name in SHEET_LANGUAGE_NAMES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row])


def confirm_buttons(
    yes_text: str, lines: SheetLines, question: type[ReplaceSheet] | type[DisconnectSheet]
) -> InlineKeyboardMarkup:
    yes = question(step=Step.YES).pack()
    no = question(step=Step.NO).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[[_button(yes_text, yes), _button(lines.cancel, no)]]
    )
