"""Yosan's answers as Telegram shows text: the model's markdown, rebuilt as formatting.

The model writes markdown (bold, lists, sometimes a table), and Telegram would show the
symbols as they are. So the answer is parsed with markdown-it and rebuilt from aiogram's
formatting nodes, which are sent as text plus entities rather than HTML: nothing needs
escaping, and a half-written answer can never leave a tag open (Telegram rejects those).

The first paragraph stays in Telegram's own font, bold total and all; everything after it
goes in the fixed-width box (bot/cell.py), so lists wrap under their own text and every
answer is the same width. Telegram has no tables, so figures get one fixed template in
that box (bot/figures.py), with name, day and amount in lined-up columns. The model
doesn't draw it: it writes a plain list ("- Fore | 3 Dec | Rp38.000"), and any list whose
lines all end in an amount is laid out this way. A markdown table, if the model writes one
anyway, gets the same look.
While an answer streams in, what is still being written is held back: a citation marker,
a list line or table row, an unclosed `**`.
"""

import re
from dataclasses import dataclass, field
from typing import Literal

from aiogram.utils.formatting import Bold, Code, Italic, Strikethrough, Text
from markdown_it import MarkdownIt
from markdown_it.token import Token

from ava.month_names import table_month_number
from bot import replies
from bot.cell import box, hanging, refitted, width
from bot.cjk_emphasis import use_cjk_friendly_emphasis
from bot.figures import NAME_DAY_AMOUNT, figure_row, has_days, laid_out
from bot.layout import short_date
from bot.lines import Lines
from bot.message_size import boxed_within_limit, fits

# A citation marker still being written at the end of the text: "[", "[ent", "[entry:2f3a",
# "[hold" or "[holding:9c1d" (A4).
UNFINISHED_CITATION = re.compile(
    r"\s*\[(?:e(?:n(?:t(?:r(?:y(?::[0-9a-fA-F-]{0,35})?)?)?)?)?|h(?:o(?:l(?:d(?:i(?:n(?:g(?::[0-9a-fA-F-]{0,35})?)?)?)?)?)?)?)?$"
)
# Marks that come in pairs; one left open at the end is still being written.
PAIRED_MARKS = ("**", "~~", "`")
BULLET = "• "
INDENT = "  "
# A day as Yosan's entries table writes it (ava/ask/answer_tables.py): "3 Dec", "3 Des 2025".
TABLE_DAY = re.compile(r"^(?P<day>\d{1,2}) (?P<month>[A-Z][a-z]{2})(?: (?P<year>\d{4}))?$")
LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])(?:\s|$)")
WRAPPERS = {"strong": Bold, "em": Italic, "s": Strikethrough}

use_cjk_friendly_emphasis()  # so "食費は**¥3,050**です" is bold (bot/cjk_emphasis.py)
_markdown = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])

BlockKind = Literal["heading", "item", "paragraph", "boxed"]  # boxed: only ever in the box


@dataclass(frozen=True)
class _Block:
    content: Text  # as the first line shows it, in Telegram's font
    kind: BlockKind
    box_lines: list[str]  # as the box shows it


@dataclass
class _Walk:
    """Where the walk through markdown-it's tokens is: lists open, a heading open."""

    blocks: list[_Block] = field(default_factory=list[_Block])
    list_depth: int = 0
    marker: str | None = None  # the bullet or number waiting for its list item's text
    is_heading: bool = False


def answer_text(markdown: str, lines: Lines, is_finished: bool = True) -> Text:
    """The answer as Telegram should show it; unfinished text holds back half-written parts.

    `lines` gives the figures box its column headers and dates in the person's language.
    """
    text = replies.without_citations(markdown)
    if not is_finished:
        text = _without_unfinished(text)
    return _joined(_blocks(_markdown.parse(text), lines), lines)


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


def _blocks(tokens: list[Token], lines: Lines) -> list[_Block]:
    walk = _Walk()
    index = 0
    while index < len(tokens):
        block, end = _figures_block(tokens, index, lines)
        if block is not None:
            walk.blocks.append(block)
            index = end
        else:
            _take(walk, tokens[index])
        index += 1
    return walk.blocks


def _figures_block(tokens: list[Token], index: int, lines: Lines) -> tuple[_Block | None, int]:
    """A table, or a top-level list of amounts, laid out by the template; None otherwise.

    A list of entries with days gets the Entry / Date / Amount header; a list of totals
    has none, and a markdown table keeps its own.
    """
    token = tokens[index]
    if token.type == "table_open":
        end = _closing(tokens, index)
        rows = _table_rows(tokens[index:end])
        laid = laid_out(rows[1:], rows[0]) if len(rows) > 1 else laid_out(rows, None)
        return _Block(Text(), "boxed", laid), end
    if token.type == "bullet_list_open" and token.level == 0:
        end = _closing(tokens, index)
        rows = _amount_rows(tokens[index:end])
        if rows:
            header = [lines.entry_header, lines.date_header, lines.amount_header]
            rows = [_with_own_day(row, lines) for row in rows]
            laid = laid_out(rows, header if has_days(rows) else None)
            return _Block(Text(), "boxed", laid), end
    return None, index


def _with_own_day(row: list[str], lines: Lines) -> list[str]:
    """An entry's "3 Dec" or "3 Des" from Yosan's table, as the person's language writes a
    short day."""
    match = TABLE_DAY.match(row[1]) if len(row) == NAME_DAY_AMOUNT else None
    month = table_month_number(match["month"]) if match is not None else None
    if match is None or month is None:
        return row
    # Kept as written, never made a real date: "29 Feb" may not exist this year, and the
    # server's year isn't the person's in the first hours of 1 January (bugs 304 and 305).
    year = int(match["year"]) if match["year"] else None
    return [row[0], short_date(int(match["day"]), month, year, lines), row[2]]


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
        row = figure_row(_plain(token))
        if row is None:
            return []
        rows.append(row)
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
        code = token.content.rstrip("\n")
        walk.blocks.append(_Block(Text(), "boxed", refitted(code).split("\n")))


def _text_block(walk: _Walk, parts: list[Text | str]) -> _Block:
    """A heading turns bold; a list item gets its bullet or number, indented by its depth."""
    plain = _plain_text(parts)
    if walk.is_heading:
        return _Block(Bold(*parts), "heading", hanging(plain))
    if walk.list_depth == 0:
        return _Block(Text(*parts), "paragraph", hanging(plain))
    indent = INDENT * (walk.list_depth - 1)
    marker, walk.marker = walk.marker, None
    first = indent + (marker or INDENT)
    item_lines = hanging(plain, first, " " * width(first))
    return _Block(Text(first, *parts), "item", item_lines)


def _plain_text(parts: list[Text | str]) -> str:
    """The words without their formatting: the box is one font, with no bold."""
    text, _ = Text(*parts).render()
    return text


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


def _joined(blocks: list[_Block], lines: Lines) -> Text:
    """The first paragraph or heading as written, then the rest of the answer in the box,
    cut to fit one Telegram message."""
    if not blocks:
        return Text()
    first = blocks[0]
    # A first paragraph too long for a message on its own (a long answer with no blank
    # line) goes in the box with the rest, which is cut to fit; sent as it is, Telegram
    # would refuse it and the answer would stop half-shown, with no 👍/👎.
    if first.kind in ("item", "boxed") or not fits(first.content):
        return boxed_within_limit([], _box_lines(blocks), lines.answer_cut)
    if len(blocks) == 1:
        return first.content
    return boxed_within_limit([first.content, "\n"], _box_lines(blocks[1:]), lines.answer_cut)


def _box_lines(blocks: list[_Block]) -> list[str]:
    return box(_box_groups(blocks)).split("\n")


def _box_groups(blocks: list[_Block]) -> list[list[str]]:
    """Blocks a blank line apart in the box; none after a heading or between list items."""
    groups: list[list[str]] = []
    for index, block in enumerate(blocks):
        before = blocks[index - 1] if index > 0 else None
        is_close = before is not None and (
            before.kind == "heading" or before.kind == block.kind == "item"
        )
        if is_close:
            groups[-1] = groups[-1] + block.box_lines
        else:
            groups.append(list(block.box_lines))
    return groups


def _table_rows(tokens: list[Token]) -> list[list[str]]:
    rows: list[list[str]] = []
    for token in tokens:
        if token.type == "tr_open":
            rows.append([])
        elif token.type == "inline" and rows:
            rows[-1].append(_plain(token))
    return rows
