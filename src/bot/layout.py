"""How the bot's messages are laid out: draft cards, what became of them, welcome, help.

The words come from the person's `Lines` (bot/lines_*.py); this module only decides
where they go and what is bold. A card is a bold first line, then the entry in the
fixed-width box (bot/cell.py): the entry on one line, name, date and amount in the same
columns as an answer's list of entries (a long name carries on to the next line), then
the kind and category:

    **Save it?**
    kopi                    7 Dec   Rp35.000
    Spent · Makan

Once a button is tapped the same message keeps the box under a new heading
("✅ Saved · 14:32"), so the person sees what they confirmed. Everything is built from
aiogram's formatting nodes and sent as text plus entities, so an entry named
"A&W <b>" needs no escaping.
"""

import re
from datetime import date, datetime
from typing import Any

from aiogram.utils.formatting import Bold, Italic, Pre, Text

from bot.cell import box, hanging, refitted
from bot.figures import laid_out
from bot.lines import Lines
from bot.replies import money

SLOT = re.compile(r"\{(\w+)\}")
CARD_SEPARATOR = " · "
SAVED_MARK = "✅ "


def filled(template: str, **slots: Text | str) -> Text:
    """A line with its `{slots}` filled in by text or formatting, e.g. a bold name."""
    pieces = SLOT.split(template)  # text, slot name, text, slot name, ...
    parts: list[Text | str] = []
    for index, piece in enumerate(pieces):
        is_slot = index % 2 == 1
        parts.append(slots[piece] if is_slot else piece)
    return Text(*parts)


def day_label(iso_day: str, lines: Lines, today: date | None = None) -> str:
    """ "Sat 6 Dec" in the person's language; the year only when it isn't this year."""
    day = date.fromisoformat(iso_day[:10])
    label = lines.date_pattern.format(
        weekday=lines.weekdays[day.weekday()], day=day.day, month=lines.months[day.month - 1]
    )
    this_year = (today or date.today()).year
    return label if day.year == this_year else f"{label} {day.year}"


def short_day(iso_day: str, lines: Lines, today: date | None = None) -> str:
    """The day in a box's Date column: "7 Dec", "12/7"; with the year if not this year."""
    day = date.fromisoformat(iso_day[:10])
    month = lines.months[day.month - 1]
    if day.year == (today or date.today()).year:
        return lines.short_date_pattern.format(day=day.day, month=month)
    return lines.short_date_with_year_pattern.format(day=day.day, month=month, year=day.year)


def _kind_and_category(entry: dict[str, Any], lines: Lines) -> str:
    parts: list[str] = []
    if entry.get("direction"):
        parts.append(lines.income if entry["direction"] == "income" else lines.spent)
    if entry.get("category"):
        parts.append(str(entry["category"]))
    return CARD_SEPARATOR.join(parts)


def _amount(entry: dict[str, Any]) -> str:
    return money(entry["amount_minor"], entry.get("currency", "IDR"))


def _entry_box(entry: dict[str, Any], lines: Lines) -> Pre:
    """The entry as one row of name, date and amount, its kind and category under it. One
    entry needs no column headers."""
    day = short_day(str(entry["occurred_on"]), lines) if entry.get("occurred_on") else ""
    if entry.get("occurred_time"):  # "16 Des 19:30"; older entries have a day only
        day = f"{day} {entry['occurred_time']}"
    rows = laid_out([[str(entry["transaction_name"]), day, _amount(entry)]], None)
    kind = _kind_and_category(entry, lines)
    return Pre(box([rows + (hanging(kind) if kind else [])]))


def draft_card(draft: dict[str, Any], lines: Lines) -> Text:
    if draft["amount_minor"] is None:
        return filled(lines.which_amount, name=Bold(draft["transaction_name"]))
    card: list[Text | str] = [Bold(lines.save_question), "\n"]
    if draft.get("confirm_currency"):
        card += [Italic(lines.implied_rupiah), "\n"]  # "25rb" from a yen-home person (D39)
    return Text(*card, _entry_box(draft, lines))


def saved_card(entry: dict[str, Any], has_photo: bool, lines: Lines) -> Text:
    """ "✅ Saved · 14:32" over the entry; the time is the person's own, as Yosan sent it."""
    heading: list[Text | str] = [SAVED_MARK, Bold(lines.saved_heading)]
    if has_photo:
        heading = [SAVED_MARK, Bold(lines.saved_with_photo_heading)]
    if entry.get("saved_at"):
        heading.append(CARD_SEPARATOR + _clock_time(str(entry["saved_at"])))
    return Text(*heading, "\n", _entry_box(entry, lines))


def _clock_time(iso_moment: str) -> str:
    """HH:MM as written in the timestamp, which carries the person's UTC offset already."""
    return datetime.fromisoformat(iso_moment).strftime("%H:%M")


def gone_card(result: dict[str, Any], lines: Lines) -> Text:
    """Why a draft's button did nothing: it was saved or turned down already, perhaps on the
    web (D37), or it's simply gone."""
    outcome, entry = result.get("outcome"), result.get("entry")
    if outcome == "saved" and entry is not None:
        return Text(Bold(lines.already_saved_heading), "\n", _entry_box(entry, lines))
    if outcome == "saved":
        return Text(lines.already_saved)  # saved, and the entry deleted since
    if outcome == "discarded":
        return Text(lines.already_discarded)
    return Text(lines.draft_gone)


def not_saved_card(card_text: str | None, lines: Lines) -> Text:
    """The card's box kept under "Not saved", so it's clear what was dropped.

    Yosan's answer to discarding doesn't say what the draft was; the card on screen does.
    The box is everything after the card's heading (and its rupiah note, if it had one),
    refitted because Telegram trims the spaces off the end of a message's last line.
    """
    box_lines = (card_text or "").split("\n")[1:]
    if box_lines and box_lines[0] == lines.implied_rupiah:
        box_lines = box_lines[1:]
    if not box_lines:
        return Text(Bold(lines.not_saved_heading))
    return Text(Bold(lines.not_saved_heading), "\n", Pre(refitted("\n".join(box_lines))))


def welcome(lines: Lines) -> Text:
    return Text(Bold(lines.greeting), "\n", lines.welcome)


def help_message(lines: Lines) -> Text:
    """`/help`: what the bot does, then each command on its own line."""
    commands = "\n".join(f"/{command} — {description}" for command, description in lines.commands)
    return Text(lines.help_intro, "\n\n", commands)


def delete_question(lines: Lines) -> Text:
    return Text(Bold(lines.delete_question), "\n", lines.delete_note)


def deletion_pending(delete_after: str, lines: Lines) -> Text:
    return filled(lines.deletion_pending, day=Bold(day_label(delete_after, lines)))
