"""How the bot's messages are laid out: draft cards, what became of them, welcome, help.

The words come from the person's `Lines` (bot/lines_*.py); this module only decides
where they go and what is bold. A draft card is a bold first line, then the details in the
fixed-width box (bot/cell.py), so every card is the same width:

    **kopi** · Rp35.000
    Spent · Makan          Sun 6 Dec
    Save it?

Once a button is tapped the same message keeps the entry in the box under a heading
("✅ Saved · 14:32"), so the person sees what they confirmed. Everything is built from
aiogram's formatting nodes and sent as text plus entities, so an entry named
"A&W <b>" needs no escaping.
"""

import re
from datetime import date, datetime
from typing import Any

from aiogram.utils.formatting import Bold, Italic, Pre, Strikethrough, Text

from bot.cell import box, two_sides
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


def _details(entry: dict[str, Any], lines: Lines) -> list[str]:
    """Kind and category on the left of the box, the day on its right edge."""
    kind_and_category: list[str] = []
    if entry.get("direction"):
        kind_and_category.append(lines.income if entry["direction"] == "income" else lines.spent)
    if entry.get("category"):
        kind_and_category.append(str(entry["category"]))
    day = day_label(str(entry["occurred_on"]), lines) if entry.get("occurred_on") else ""
    if not kind_and_category and not day:
        return []
    return two_sides(CARD_SEPARATOR.join(kind_and_category), day)


def _amount(entry: dict[str, Any]) -> str:
    return money(entry["amount_minor"], entry.get("currency", "IDR"))


def _entry_box(entry: dict[str, Any], lines: Lines) -> Pre:
    """The whole entry in the box: name and amount, then the details."""
    name_line = two_sides(str(entry["transaction_name"]), _amount(entry))
    return Pre(box([name_line + _details(entry, lines)]))


def draft_card(draft: dict[str, Any], lines: Lines) -> Text:
    if draft["amount_minor"] is None:
        return filled(lines.which_amount, name=Bold(draft["transaction_name"]))
    card: list[Text | str] = [Bold(draft["transaction_name"]), CARD_SEPARATOR + _amount(draft)]
    details = _details(draft, lines)
    card += ["\n", Pre(box([details]))] if details else ["\n"]
    if draft.get("confirm_currency"):
        card += [Italic(lines.implied_rupiah), "\n"]  # "25rb" from a yen-home person (D39)
    return Text(*card, lines.save_question)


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
    """The heading over the card's first line struck through, so it's clear what was dropped.

    Only a full draft card's first line ("kopi · Rp35.000") is kept; Yosan's answer to
    discarding doesn't say what the draft was, and the card on screen does.
    """
    first_line = (card_text or "").split("\n")[0]
    if CARD_SEPARATOR not in first_line:
        return Text(Bold(lines.not_saved_heading))
    return Text(Bold(lines.not_saved_heading), "\n", Strikethrough(first_line))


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
