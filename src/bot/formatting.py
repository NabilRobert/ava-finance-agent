"""Yosan's answers as Telegram shows text: the model's markdown, rebuilt as formatting.

The model writes markdown (bold, lists, sometimes a table), and Telegram would show the
symbols as they are. So the answer is parsed with markdown-it and rebuilt from aiogram's
formatting nodes, which are sent as text plus entities rather than HTML: nothing needs
escaping, and a half-written answer can never leave a tag open (Telegram rejects those).

Telegram has no tables, so a table becomes a monospace block with its columns lined up.
While an answer streams in, what is still being written is held back: a citation marker,
a table row, an unclosed `**`.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal

from aiogram.utils.formatting import Bold, Code, Italic, Pre, Strikethrough, Text
from markdown_it import MarkdownIt
from markdown_it.token import Token

from bot import replies

# A citation marker still being written at the end of the text: "[", "[ent", "[entry:2f3a".
UNFINISHED_CITATION = re.compile(r"\s*\[(?:e(?:n(?:t(?:r(?:y(?::[0-9a-fA-F-]{0,35})?)?)?)?)?)?$")
# Marks that come in pairs; one left open at the end is still being written.
PAIRED_MARKS = ("**", "~~", "`")
BULLET = "• "
INDENT = "  "
COLUMN_GAP = "  "
# A phone shows about 32 monospace characters before it wraps the line and breaks the columns.
MAX_CELL_WIDTH = 16
AMOUNT_CELL = re.compile(r"^[-+]?(?:Rp|¥)?\s?[\d.,]+$")
WRAPPERS = {"strong": Bold, "em": Italic, "s": Strikethrough}

_markdown = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])

BlockKind = Literal["heading", "item", "paragraph"]


@dataclass(frozen=True)
class _Block:
    content: Text
    kind: BlockKind


@dataclass
class _Walk:
    """Where the walk through markdown-it's tokens is: lists open, a heading open."""

    blocks: list[_Block] = field(default_factory=list[_Block])
    list_depth: int = 0
    marker: str | None = None  # the bullet or number waiting for its list item's text
    is_heading: bool = False


def answer_text(markdown: str, is_finished: bool = True) -> Text:
    """The answer as Telegram should show it; unfinished text holds back half-written parts."""
    text = replies.without_citations(markdown)
    if not is_finished:
        text = _without_unfinished(text)
    return _joined(_blocks(_markdown.parse(text)))


def _without_unfinished(text: str) -> str:
    text = UNFINISHED_CITATION.sub("", text)
    return _without_open_marks(_without_unfinished_table(text))


def _without_unfinished_table(text: str) -> str:
    """Drops a table row still being written, and a header whose divider hasn't come yet."""
    lines = text.split("\n")
    if _is_table_line(lines[-1]):
        lines.pop()
    table_lines = 0
    for line in reversed(lines):
        if not _is_table_line(line):
            break
        table_lines += 1
    if table_lines == 1:
        lines.pop()
    return "\n".join(lines)


def _is_table_line(line: str) -> bool:
    return line.lstrip().startswith("|")


def _without_open_marks(text: str) -> str:
    head, newline, last_line = text.rpartition("\n")
    for mark in PAIRED_MARKS:
        if last_line.count(mark) % 2:
            before, _, after = last_line.rpartition(mark)
            last_line = before + after
    return head + newline + last_line


def _blocks(tokens: list[Token]) -> list[_Block]:
    walk = _Walk()
    index = 0
    while index < len(tokens):
        if tokens[index].type == "table_open":
            end = _index_of("table_close", tokens, index)
            walk.blocks.append(_Block(_table(tokens[index:end]), "paragraph"))
            index = end
        else:
            _take(walk, tokens[index])
        index += 1
    return walk.blocks


def _index_of(token_type: str, tokens: list[Token], start: int) -> int:
    for index in range(start, len(tokens)):
        if tokens[index].type == token_type:
            return index
    return len(tokens)


def _take(walk: _Walk, token: Token) -> None:
    kind = token.type
    if kind in ("bullet_list_open", "ordered_list_open"):
        walk.list_depth += 1
    elif kind in ("bullet_list_close", "ordered_list_close"):
        walk.list_depth -= 1
    elif kind == "list_item_open":
        walk.marker = f"{token.info}. " if token.info else BULLET
    elif kind in ("heading_open", "heading_close"):
        walk.is_heading = kind == "heading_open"
    elif kind == "inline":
        walk.blocks.append(_text_block(walk, _inline(token.children or [])))
    elif kind in ("fence", "code_block"):
        walk.blocks.append(_Block(Pre(token.content.rstrip("\n")), "paragraph"))


def _text_block(walk: _Walk, parts: list[Text | str]) -> _Block:
    """A heading turns bold; a list item gets its bullet or number, indented by its depth."""
    if walk.is_heading:
        return _Block(Bold(*parts), "heading")
    if walk.list_depth == 0:
        return _Block(Text(*parts), "paragraph")
    indent = INDENT * (walk.list_depth - 1)
    marker, walk.marker = walk.marker, None
    return _Block(Text(indent, marker or INDENT, *parts), "item")


def _inline(children: list[Token]) -> list[Text | str]:
    """Bold, italics, strikethrough and code; a link shows its words only, never its address."""
    stack: list[list[Text | str]] = [[]]
    for child in children:
        name, _, edge = child.type.rpartition("_")
        if name in WRAPPERS and edge == "open":
            stack.append([])
        elif name in WRAPPERS and edge == "close":
            inner = stack.pop()
            stack[-1].append(WRAPPERS[name](*inner))
        elif child.type == "code_inline":
            stack[-1].append(Code(child.content))
        elif child.type in ("softbreak", "hardbreak"):
            stack[-1].append("\n")
        else:
            stack[-1].append(child.content)
    return stack[0]


def _joined(blocks: list[_Block]) -> Text:
    """A blank line between paragraphs; none after a heading or between items of a list."""
    parts: list[Text | str] = []
    for index, block in enumerate(blocks):
        if index > 0:
            before = blocks[index - 1]
            is_close = before.kind == "heading" or before.kind == block.kind == "item"
            parts.append("\n" if is_close else "\n\n")
        parts.append(block.content)
    return Text(*parts)


def _table(tokens: list[Token]) -> Pre:
    """Columns padded to line up; amounts lined up on the right, under a dashed rule."""
    rows = _table_rows(tokens)
    if not rows:
        return Pre("")
    columns = max(len(row) for row in rows)
    rows = [row + [""] * (columns - len(row)) for row in rows]
    widths = [max(_width(row[column]) for row in rows) for column in range(columns)]
    body = rows[1:]
    is_amount = [
        bool(body) and all(AMOUNT_CELL.match(row[col]) for row in body) for col in range(columns)
    ]
    lines = [_table_line(row, widths, is_amount) for row in rows]
    lines.insert(1, COLUMN_GAP.join("-" * width for width in widths))
    return Pre("\n".join(lines))


def _table_rows(tokens: list[Token]) -> list[list[str]]:
    rows: list[list[str]] = []
    for token in tokens:
        if token.type == "tr_open":
            rows.append([])
        elif token.type == "inline" and rows:
            words = "".join(child.content for child in token.children or [])
            rows[-1].append(_shortened(words))
    return rows


def _table_line(row: list[str], widths: list[int], is_amount: list[bool]) -> str:
    cells: list[str] = []
    for cell, width, is_right in zip(row, widths, is_amount, strict=True):
        padding = " " * (width - _width(cell))
        cells.append(padding + cell if is_right else cell + padding)
    return COLUMN_GAP.join(cells).rstrip()


def _shortened(cell: str) -> str:
    if _width(cell) <= MAX_CELL_WIDTH:
        return cell
    while _width(cell) > MAX_CELL_WIDTH - 1:
        cell = cell[:-1]
    return cell + "…"


def _width(text: str) -> int:
    """Columns on screen: Japanese and other wide characters take two."""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)
