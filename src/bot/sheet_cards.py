"""The Google Sheet's messages and buttons on Telegram (A6a): the switch, the connected sheet
with its buttons (the Catatan tabs' switch among them, sheet 2.1), and a lost one. The words
are bot/sheet_lines.py's; this only lays them out. Connecting is the walkthrough's
(bot/sheet_walk.py).
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.formatting import Text

from ava import offered_languages
from ava_client.sheet import SheetConnectionResponse
from bot import replies
from bot.layout import day_label
from bot.sheet_button_data import (
    DisconnectSheet,
    EntriesOff,
    EntriesOn,
    RefreshSheet,
    ReplaceSheet,
    RetrySheet,
    SheetLanguage,
    Step,
    SwitchSheet,
)
from bot.sheet_lines import SHEET_LANGUAGE_NAMES, SheetLines

SECONDS_PER_MINUTE = 60
# Google failing this long is said on the card (design, "Google isn't answering"); shorter
# blips pass unseen, as on the web (web/src/lib/sheet.ts: isGoogleDown).
GOOGLE_DOWN_AFTER = timedelta(hours=24)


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


def local_when(iso: str, time_zone: str, language: str) -> str:
    """'Sab, 14 Des 10:32' in the person's own time (D43)."""
    local = datetime.fromisoformat(iso).astimezone(ZoneInfo(time_zone))
    day_lines = replies.lines_in(language)
    return f"{day_label(local.date().isoformat(), day_lines)} {local:%H:%M}"


def is_google_down(failing_since: str | None, now: datetime) -> bool:
    if not failing_since:
        return False
    return now - datetime.fromisoformat(failing_since) >= GOOGLE_DOWN_AFTER


def sheet_page_url(web_url: str) -> str:
    """The web's own Google Sheet page, which also has the Catatan switch."""
    return f"{web_url.rstrip('/')}{replies.WebPage.SHEET}"


def connected_message(
    sheet: SheetConnectionResponse, time_zone: str, lines: SheetLines, language: str, web_url: str
) -> Text:
    """The sheet's link and when it was last written; a paused sheet or Google failing for a
    day says so under it. Then that the sheet is read-only (Yosan never reads it back), and
    the web's Google Sheet page. The page is a link in the text, not a button: Telegram
    refuses a button to a local address, as a test run's web has."""
    written = sheet.get("written_at")
    if written:
        when = lines.updated.format(when=local_when(written, time_zone, language))
    else:
        when = lines.not_written_yet
    parts: list[str] = [lines.sheet_at, "\n", str(sheet["link"]), "\n", when]
    if sheet["status"] == "paused":
        parts += ["\n\n", lines.paused]
    elif is_google_down(sheet.get("failing_since"), datetime.now(UTC)):
        parts += ["\n\n", lines.google_down]
    parts += ["\n\n", lines.read_only, "\n\n", lines.web_page, "\n", sheet_page_url(web_url)]
    return Text(*parts)


def entries_button(is_on: bool, lines: SheetLines) -> InlineKeyboardButton:
    """📒 the Catatan tabs' switch (sheet 2.1): it names what a tap does."""
    if is_on:
        return _button(lines.entries_off_button, EntriesOff().pack())
    return _button(lines.entries_on_button, EntriesOn(step=Step.ASK).pack())


def connected_buttons(
    link: str, lines: SheetLines, is_paused: bool, entries_on: bool
) -> InlineKeyboardMarkup:
    """A paused sheet has 🔁 in place of 🔄: the queue won't write it, but one try now may
    go through once Yosan's own request is fixed."""
    rows = [[InlineKeyboardButton(text=lines.open_button, url=link)]]
    if is_paused:
        rows.append([_button(lines.retry_button, RetrySheet().pack())])
    else:
        rows.append([_button(lines.refresh_button, RefreshSheet().pack())])
    rows += [
        [entries_button(entries_on, lines)],
        [_button(lines.language_button, SheetLanguage().pack())],
        [
            _button(lines.replace_button, ReplaceSheet(step=Step.ASK).pack()),
            _button(lines.disconnect_button, DisconnectSheet(step=Step.ASK).pack()),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def entries_notice_buttons(notice_version: int, lines: SheetLines) -> InlineKeyboardMarkup:
    yes = EntriesOn(step=Step.YES, notice_version=notice_version).pack()
    no = EntriesOn(step=Step.NO).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[[_button(lines.entries_yes, yes), _button(lines.not_now, no)]]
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
    """Each offered sheet language named in itself (D154)."""
    row = [
        _button(SHEET_LANGUAGE_NAMES[code], SheetLanguage(language=code).pack())
        for code in SHEET_LANGUAGE_NAMES
        if offered_languages.is_offered(code)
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
