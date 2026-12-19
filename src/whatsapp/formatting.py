"""The bot's messages rewritten for WhatsApp (D69): the same words, WhatsApp's own marks.

The bot lays every message out as aiogram formatting (src/bot/layout.py), so a draft's card
or the daily summary is built once for both chats. Telegram shows it as entities; WhatsApp
has only a few marks in the text itself: *bold*, _italic_ and `code`. The bot's fixed-width
box is 55 letters wide, which wraps on a phone in WhatsApp, so each box line becomes its
columns joined by " · " instead ("kopi · 7 Des · Rp35.000"). A link keeps its address.

WhatsApp shows a mark only when no space sits just inside it, so spaces move outside.
"""

import re
from typing import Final

from aiogram.types import MessageEntity
from aiogram.utils.formatting import Text

UTF16: Final = "utf-16-le"  # Telegram counts entity offsets in UTF-16 code units
UNIT_BYTES: Final = 2
MARKS: Final = {"bold": "*", "italic": "_", "code": "`", "strikethrough": "~"}
COLUMN_GAP: Final = re.compile(r"[ 　]{2,}")  # two spaces or more part a box's columns
COLUMN_JOIN: Final = " · "


def as_whatsapp(content: Text) -> str:
    """The message's text with WhatsApp's marks in place of Telegram's entities."""
    text, entities = content.render()
    return _rendered(text.encode(UTF16), 0, list(entities or []))


def _rendered(units: bytes, start: int, entities: list[MessageEntity]) -> str:
    """The text from `start` (in UTF-16 units) to the end of `units`, entities applied.

    Entities come in order and nest without overlapping, as aiogram renders them."""
    parts: list[str] = []
    position = start
    remaining = sorted(entities, key=lambda each: (each.offset, -each.length))
    while remaining:
        entity = remaining.pop(0)
        end = entity.offset + entity.length
        inside = [each for each in remaining if each.offset + each.length <= end]
        remaining = [each for each in remaining if each.offset >= end]
        parts.append(_decoded(units, position, entity.offset))
        inner = _rendered(units[: end * UNIT_BYTES], entity.offset, inside)
        parts.append(_marked(inner, entity))
        position = end
    parts.append(_decoded(units, position, len(units) // UNIT_BYTES))
    return "".join(parts)


def _decoded(units: bytes, start: int, end: int) -> str:
    return units[start * UNIT_BYTES : end * UNIT_BYTES].decode(UTF16)


def _marked(inner: str, entity: MessageEntity) -> str:
    if entity.type == "pre":
        return _box_as_lines(inner)
    if entity.type == "text_link" and entity.url:
        return f"{inner} ({entity.url})"
    mark = MARKS.get(entity.type)
    body = inner.strip()
    if mark is None or not body:
        return inner
    leading = inner[: len(inner) - len(inner.lstrip())]
    trailing = inner[len(inner.rstrip()) :]
    return f"{leading}{mark}{body}{mark}{trailing}"


def _box_as_lines(box: str) -> str:
    """A fixed-width box as plain lines: its columns joined, its padding gone."""
    lines = [COLUMN_JOIN.join(COLUMN_GAP.split(line.strip())) for line in box.split("\n")]
    return "\n".join(lines).strip("\n")
