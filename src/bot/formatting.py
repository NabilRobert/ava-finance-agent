"""Yosan's answers as Telegram shows text: the model's markdown, rebuilt as formatting.

The model writes markdown (bold, lists, sometimes a table), and Telegram would show the
symbols as they are. So the answer is parsed with markdown-it and rebuilt from aiogram's
formatting nodes, which are sent as text plus entities rather than HTML: nothing needs
escaping, and a half-written answer can never leave a tag open (Telegram rejects those).

Telegram has no tables, so figures are laid out by one fixed template, a monospace block
with names on the left and amounts lined up on the right. The model doesn't draw it: it
writes a plain list ("- Makan: Rp185.000"), and any list whose lines all end in an amount
is laid out this way. A markdown table, if the model writes one anyway, gets the same look.
While an answer streams in, what is still being written is held back: a citation marker,
a list line or table row, an unclosed `**`.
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
# A phone shows about 35 monospace characters before it wraps a line itself and breaks the
# columns. So a longer name wraps onto the next line inside the block, never cut: a list's
# name at 22 (beside an amount as long as "Rp1.250.000"), a table cell at 16.
LABEL_WRAP_WIDTH = 22
CELL_WRAP_WIDTH = 16
AMOUNT_CELL = re.compile(r"^[-+]?(?:Rp|¥)?\s?[\d.,]+$")
# A list line laid out as figures: "Makan: Rp185.000", "Fore, 3 Dec - Rp38.000", "Ramen ¥900".
AMOUNT_LINE = re.compile(
    r"^(?P<label>.+?)\s*[:\u2013\u2014-]?\s+(?P<amount>[-+]?(?:Rp|¥)\s?\d[\d.,]*)$"
)
LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])(?:\s|$)")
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
    return _without_open_marks(_without_unfinished_lines(text))


def _without_unfinished_lines(text: str) -> str:
    """Drops a list line or table row still being written, so a list of figures doesn't
    flicker between bullets and a block, and a table header whose divider hasn't come yet."""
    lines = text.split("\n")
    if _is_table_line(lines[-1]) or LIST_LINE.match(lines[-1]):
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
        block, end = _figures_block(tokens, index)
        if block is not None:
            walk.blocks.append(block)
            index = end
        else:
            _take(walk, tokens[index])
        index += 1
    return walk.blocks


def _figures_block(tokens: list[Token], index: int) -> tuple[_Block | None, int]:
    """A table, or a top-level list of amounts, laid out by the template; None otherwise."""
    token = tokens[index]
    if token.type == "table_open":
        end = _closing(tokens, index)
        rows = _table_rows(tokens[index:end])
        return _Block(Pre(_aligned(rows, CELL_WRAP_WIDTH, has_header=True)), "paragraph"), end
    if token.type == "bullet_list_open" and token.level == 0:
        end = _closing(tokens, index)
        rows = _amount_rows(tokens[index:end])
        if rows:
            laid_out = _aligned(rows, LABEL_WRAP_WIDTH, has_header=False)
            return _Block(Pre(laid_out), "paragraph"), end
    return None, index


def _closing(tokens: list[Token], start: int) -> int:
    """The index of the token that closes `tokens[start]`: the same kind, at the same level."""
    closing_type = tokens[start].type.replace("_open", "_close")
    for index in range(start + 1, len(tokens)):
        if tokens[index].type == closing_type and tokens[index].level == tokens[start].level:
            return index
    return len(tokens)


def _amount_rows(tokens: list[Token]) -> list[list[str]]:
    """Each line's name and amount, or nothing if any line isn't "name: amount" or nests."""
    rows: list[list[str]] = []
    for token in tokens[1:]:
        if token.type in ("bullet_list_open", "ordered_list_open"):
            return []
        if token.type != "inline":
            continue
        match = AMOUNT_LINE.match(_plain(token))
        if match is None:
            return []
        rows.append([match["label"], match["amount"].replace(" ", "")])
    return rows


def _plain(token: Token) -> str:
    return "".join(child.content for child in token.children or [])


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


def _aligned(rows: list[list[str]], wrap_width: int, has_header: bool) -> str:
    """The template: columns padded to line up, amounts on the right, long names wrapped
    onto more lines, and a dashed rule under a header."""
    if not rows:
        return ""
    columns = max(len(row) for row in rows)
    rows = [row + [""] * (columns - len(row)) for row in rows]
    body = rows[1:] if has_header else rows
    is_amount = [
        bool(body) and all(AMOUNT_CELL.match(row[col]) for row in body) for col in range(columns)
    ]
    screen_rows = [_screen_lines(row, is_amount, wrap_width) for row in rows]
    flat = [line for lines in screen_rows for line in lines]
    widths = [max(_width(line[column]) for line in flat) for column in range(columns)]
    lines = [_table_line(line, widths, is_amount) for line in flat]
    if has_header:
        lines.insert(len(screen_rows[0]), COLUMN_GAP.join("-" * width for width in widths))
    return "\n".join(lines)


def _screen_lines(row: list[str], is_amount: list[bool], wrap_width: int) -> list[list[str]]:
    """One row as the lines it takes on screen: a long name wraps, the amount stays on the
    first line."""
    cells: list[list[str]] = []
    for cell, is_right in zip(row, is_amount, strict=True):
        cells.append([cell] if is_right else _wrapped(cell, wrap_width))
    height = max(len(cell_lines) for cell_lines in cells)
    lines: list[list[str]] = []
    for line_number in range(height):
        line: list[str] = []
        for cell_lines in cells:
            line.append(cell_lines[line_number] if line_number < len(cell_lines) else "")
        lines.append(line)
    return lines


def _wrapped(text: str, max_width: int) -> list[str]:
    """Word-wrapped to the width; a word longer than a line (or unspaced Japanese) is split."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if _width(candidate) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        while _width(current) > max_width:
            head = _fitting(current, max_width)
            lines.append(head)
            current = current[len(head) :]
    lines.append(current)
    return lines


def _fitting(text: str, max_width: int) -> str:
    """The longest start of the text that fits the width."""
    end = len(text)
    while end > 1 and _width(text[:end]) > max_width:
        end -= 1
    return text[:end]


def _table_rows(tokens: list[Token]) -> list[list[str]]:
    rows: list[list[str]] = []
    for token in tokens:
        if token.type == "tr_open":
            rows.append([])
        elif token.type == "inline" and rows:
            rows[-1].append(_plain(token))
    return rows


def _table_line(row: list[str], widths: list[int], is_amount: list[bool]) -> str:
    cells: list[str] = []
    for cell, width, is_right in zip(row, widths, is_amount, strict=True):
        padding = " " * (width - _width(cell))
        cells.append(padding + cell if is_right else cell + padding)
    return COLUMN_GAP.join(cells).rstrip()


def _width(text: str) -> int:
    """Columns on screen: Japanese and other wide characters take two."""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)
