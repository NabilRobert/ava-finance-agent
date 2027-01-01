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
from collections.abc import Mapping
from datetime import UTC, date, datetime

from aiogram.utils.formatting import Bold, Italic, Pre, Text

from ava.people.default_zone import default_day
from ava_client import json_object
from bot.card_entry import CardEntry, card_entry_of
from bot.cell import box, hanging, refitted
from bot.figures import laid_out
from bot.frozen import InChat, read_frozen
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
    return label if _is_this_year(day, today) else f"{label} {day.year}"


def short_day(iso_day: str, lines: Lines, today: date | None = None) -> str:
    """The day in a box's Date column: "7 Dec", "12/7"; with the year if not this year."""
    day = date.fromisoformat(iso_day[:10])
    return short_date(day.day, day.month, None if _is_this_year(day, today) else day.year, lines)


def _is_this_year(day: date, today: date | None) -> bool:
    """`today` None is today in Jakarta, never the server's: on 1 January the server (UTC)
    stays in last year until 07:00 there (bug 304). The bot isn't told each person's zone,
    so in WITA, WIT and Japan the year changes an hour or two late."""
    return day.year == (today or default_day(datetime.now(UTC))).year


def short_date(day: int, month: int, year: int | None, lines: Lines) -> str:
    """A day and month as the person's language writes them short; `year` None leaves it out."""
    name = lines.months[month - 1]
    if year is None:
        return lines.short_date_pattern.format(day=day, month=name)
    return lines.short_date_with_year_pattern.format(day=day, month=name, year=year)


def _kind_and_category(entry: CardEntry, lines: Lines) -> str:
    parts: list[str] = []
    if entry.direction:
        parts.append(lines.income if entry.direction == "income" else lines.spent)
    if entry.category:
        parts.append(entry.category)
    return CARD_SEPARATOR.join(parts)


def _amount(entry: CardEntry) -> str:
    assert entry.amount_minor is not None  # draft_card asks for an amount before the box
    return money(entry.amount_minor, entry.currency)


def _entry_box(entry: CardEntry, lines: Lines) -> Pre:
    """The entry as one row of name, date and amount, its kind and category under it. One
    entry needs no column headers."""
    day = short_day(entry.occurred_on, lines) if entry.occurred_on else ""
    if entry.occurred_time:  # "16 Des 19:30"; older entries have a day only
        day = f"{day} {entry.occurred_time}"
    rows = laid_out([[entry.transaction_name, day, _amount(entry)]], None)
    kind = _kind_and_category(entry, lines)
    return Pre(box([rows + (hanging(kind) if kind else [])]))


def draft_card(draft: Mapping[str, object], lines: Lines) -> Text:
    entry = card_entry_of(draft)
    if entry.amount_minor is None:
        return filled(lines.which_amount, name=Bold(entry.transaction_name))
    card: list[Text | str] = [Bold(lines.save_question), "\n"]
    if entry.confirm_currency:
        card += [Italic(lines.implied_rupiah), "\n"]  # "25rb" from a yen-home person (D39)
    return Text(*card, _entry_box(entry, lines))


def saved_card(saved: Mapping[str, object], has_photo: bool, lines: Lines) -> Text:
    """ "✅ Saved · 14:32" over the entry; the time is the person's own, as Yosan sent it."""
    entry = card_entry_of(saved)
    heading: list[Text | str] = [SAVED_MARK, Bold(lines.saved_heading)]
    if has_photo:
        heading = [SAVED_MARK, Bold(lines.saved_with_photo_heading)]
    if entry.saved_at:
        heading.append(CARD_SEPARATOR + _clock_time(entry.saved_at))
    return Text(*heading, "\n", _entry_box(entry, lines))


def _clock_time(iso_moment: str) -> str:
    """HH:MM as written in the timestamp, which carries the person's UTC offset already."""
    return datetime.fromisoformat(iso_moment).strftime("%H:%M")


def gone_card(result: Mapping[str, object], lines: Lines, chat: InChat) -> Text:
    """Why a draft's button did nothing: it was saved or turned down already, perhaps on the
    web (D37), the account was frozen since, or it's simply gone."""
    frozen = read_frozen(result)
    if frozen is not None:  # since the card was shown (D102, D160)
        return Text(frozen.line(chat))
    outcome, entry = result.get("outcome"), result.get("entry")
    if outcome == "saved" and entry is not None:
        shown = _entry_box(card_entry_of(json_object(entry)), lines)
        return Text(Bold(lines.already_saved_heading), "\n", shown)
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


def help_message(lines: Lines, *more: str | None) -> Text:
    """`/help`: what the bot does, then each command on its own line, then the lines for
    "paket" (bot/plan_messages.py: plan_help), WhatsApp (bot/whatsapp_connect.py:
    whatsapp_too) and the support email (bot/support_lines.py); a None is left out, as while
    plans or WhatsApp are off."""
    commands = "\n".join(f"/{command} — {description}" for command, description in lines.commands)
    parts = [lines.help_intro, commands, *(each for each in more if each is not None)]
    return Text("\n\n".join(parts))


def delete_question(lines: Lines, *, keeps_payments: bool) -> Text:
    """`keeps_payments`: they paid for a plan, and that record stays (D145)."""
    question = Text(Bold(lines.delete_question), "\n", lines.delete_note)
    return question + Text("\n", lines.delete_keeps_payments) if keeps_payments else question


def deletion_pending(delete_after: str, lines: Lines) -> Text:
    return filled(lines.deletion_pending, day=Bold(day_label(delete_after, lines)))
