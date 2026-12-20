"""The box every Telegram message is laid out in, and the check each message passes on its way out.

A message is a short bold first line in Telegram's own font, then a monospace box:

    **Rp120.000** on food this week.
    Entry                      Date      Amount
    Makan siang di restoran    5 Dec   Rp50.000
    padang sederhana

Every box line is exactly BLOCK_WIDTH wide, padded with spaces, so every message is the
same width on a phone. Text that wraps carries on under where its column starts, like a
wrapped spreadsheet cell.

Japanese characters are not two letters wide on a phone but five thirds of one: phone
monospace fonts draw letters 0.6 em wide and Japanese 1 em. So a cell's Japanese
characters are counted in threes (three take exactly five columns), and the cell is padded
with Japanese-width spaces up to the next three, which puts every column after it on an
exact letter position. `sendable` checks a message before it is sent and, if a box line
is the wrong width, lays that box out again first.
"""

import logging
import re
import unicodedata
from typing import TypedDict

from aiogram.types import MessageEntity
from aiogram.utils.formatting import Text

# The box's width in letters, as chosen on a phone after the calibration previews.
BLOCK_WIDTH = 55
WIDE_SPACE = "\u3000"  # the ideographic space: as wide as a Japanese character
WIDE_GROUP = 3  # three wide characters take exactly ...
WIDE_GROUP_COLUMNS = 5  # ... five columns
BOX_ENTITY = "pre"
UTF16 = "utf-16-le"  # Telegram counts entity offsets in UTF-16 code units
UNIT_BYTES = 2

# The start of a box line that its wrapped lines go past: indent, then "• " or "2. ".
LINE_MARKER = re.compile(r"^\s*(?:[•\-*] |\d+[.)] )?")

log = logging.getLogger(__name__)


def _is_wide(char: str) -> bool:
    return unicodedata.east_asian_width(char) in "WF"


def _wide_spaces_needed(text: str) -> int:
    """Japanese-width spaces that round the text's wide characters up to a group of three."""
    return -sum(_is_wide(char) for char in text) % WIDE_GROUP


def width(text: str) -> int:
    """Columns the text takes once padded: wide characters counted in groups of three."""
    wide = sum(_is_wide(char) for char in text)
    groups = (wide + _wide_spaces_needed(text)) // WIDE_GROUP
    return len(text) - wide + groups * WIDE_GROUP_COLUMNS


def padded(text: str, is_right: bool = False, to_width: int = BLOCK_WIDTH) -> str:
    padding = WIDE_SPACE * _wide_spaces_needed(text) + " " * (to_width - width(text))
    return padding + text if is_right else text + padding


def wrapped(text: str, max_width: int) -> list[str]:
    """Word-wrapped to the width; a word longer than a line (or unspaced Japanese) is split."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if width(candidate) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        while width(current) > max_width:
            head = _fitting(current, max_width)
            lines.append(head)
            current = current[len(head) :]
    lines.append(current)
    return lines


def _fitting(text: str, max_width: int) -> str:
    """The longest start of the text that fits the width (one character at least).

    Grown from the start, not shrunk from the end: a line holds at most a box's width of
    characters, while shrinking measured the whole rest of an unspaced Japanese paragraph
    at every step, so a long answer took minutes. Width never falls as text is added, so
    both find the same start."""
    end = 1
    while end < len(text) and width(text[: end + 1]) <= max_width:
        end += 1
    return text[:end]


def hanging(text: str, first: str = "", rest: str = "") -> list[str]:
    """Box lines for text after a marker ("• "): wrapped lines start under the text, not it."""
    lines: list[str] = []
    for paragraph_line in text.split("\n"):
        prefix_width = max(width(first), width(rest))
        for line in wrapped(paragraph_line, BLOCK_WIDTH - prefix_width):
            lines.append(padded((rest if lines else first) + line))
    return lines


def box(blocks: list[list[str]]) -> str:
    """The blocks' lines one under another, a blank line between blocks."""
    lines: list[str] = []
    for block in blocks:
        if lines and block:
            lines.append(padded(""))
        lines += block
    return "\n".join(lines)


def box_problems(content: Text) -> list[str]:
    """What breaks the layout: a box line that isn't exactly BLOCK_WIDTH wide, or whose
    Japanese characters aren't padded to a group of three (it would end off the edge)."""
    problems: list[str] = []
    text, entities = content.render()
    for entity in entities:
        if entity.type != BOX_ENTITY:
            continue
        for number, line in enumerate(_entity_text(text, entity).split("\n"), start=1):
            if _wide_spaces_needed(line):
                problems.append(f"box line {number} has Japanese characters not in threes")
            if width(line) != BLOCK_WIDTH:
                problems.append(f"box line {number} is {width(line)} wide, not {BLOCK_WIDTH}")
    return problems


class SendArguments(TypedDict):
    """A message's text as aiogram sends it: `message.answer(**sendable(content))`."""

    text: str
    entities: list[MessageEntity]  # the bold, italic and box parts, by UTF-16 offset
    parse_mode: None  # the entities say it all: no Markdown or HTML on top


def sendable(content: Text) -> SendArguments:
    """The message's send arguments, its boxes laid out again first if the check fails.
    The same arguments as aiogram's `Text.as_kwargs()`."""
    problems = box_problems(content)
    text, entities = content.render()
    if not problems:
        return {"text": text, "entities": entities, "parse_mode": None}
    log.warning("reworking a message before sending it: %s", "; ".join(problems))
    for entity in sorted(entities, key=lambda each: each.offset, reverse=True):
        if entity.type == BOX_ENTITY:
            text, entities = _with_box_refitted(text, entities, entity)
    return {"text": text, "entities": entities, "parse_mode": None}


def refitted(box_text: str) -> str:
    """A box's lines padded to the width, its columns kept. Only a line too wide is
    wrapped, and its wrapped lines start under its text, past any indent and bullet."""
    lines: list[str] = []
    for line in box_text.split("\n"):
        body = line.rstrip(" ")
        if width(body) <= BLOCK_WIDTH:
            lines.append(padded(body))
            continue
        marker = LINE_MARKER.match(body)
        first = marker.group() if marker else ""
        lines += hanging(body[len(first) :], first, " " * len(first))
    return "\n".join(lines)


def _entity_text(text: str, entity: MessageEntity) -> str:
    units = text.encode(UTF16)
    start, end = entity.offset * UNIT_BYTES, (entity.offset + entity.length) * UNIT_BYTES
    return units[start:end].decode(UTF16)


def _with_box_refitted(
    text: str, entities: list[MessageEntity], box_entity: MessageEntity
) -> tuple[str, list[MessageEntity]]:
    """The text with one box replaced by its refitted lines, later entities moved along."""
    units = text.encode(UTF16)
    start = box_entity.offset * UNIT_BYTES
    end = start + box_entity.length * UNIT_BYTES
    new_box = refitted(_entity_text(text, box_entity)).encode(UTF16)
    shift = (len(new_box) - (end - start)) // UNIT_BYTES
    moved: list[MessageEntity] = []
    for entity in entities:
        if entity is box_entity:
            entity = entity.model_copy(update={"length": len(new_box) // UNIT_BYTES})
        elif entity.offset > box_entity.offset:
            entity = entity.model_copy(update={"offset": entity.offset + shift})
        moved.append(entity)
    return (units[:start] + new_box + units[end:]).decode(UTF16), moved
