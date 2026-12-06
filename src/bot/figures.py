"""The one template for figures on Telegram: a monospace block with its columns lined up.

    Entry          Date    Amount
    Fore           3 Dec   Rp38.000
    Kopi Kenangan  5 Dec   Rp32.000

The rows come from the model's list lines ("- Fore | 3 Dec | Rp38.000", or
"- Makan: Rp185.000" for a total) or from a markdown table; the model never draws the
block itself. It is at most BLOCK_WIDTH wide, what a phone shows without wrapping a line
and breaking the columns. The name column takes the width the date and amount leave, and
a longer name wraps onto the next lines inside it: names are never cut.
"""

import re
import unicodedata

# The widest block a phone shows on one line: the width of the approved example. Lower it
# if a phone wraps the block's lines.
BLOCK_WIDTH = 32
MIN_NAME_WIDTH = 8  # below this, a name would wrap on nearly every word
COLUMN_GAP = "  "
AMOUNT_CELL = re.compile(r"^[-+]?(?:Rp|¥)?\s?\d[\d.,]*$")
# "Makan: Rp185.000", "Fore, 3 Dec - Rp38.000", "Ramen ¥900".
DASHES = "\u2013\u2014"  # en and em dash, written out so they read as what they are
AMOUNT_LINE = re.compile(
    rf"^(?P<label>.+?)\s*[:{DASHES}-]?\s+(?P<amount>[-+]?(?:Rp|¥)\s?\d[\d.,]*)$"
)
NAME_DAY_AMOUNT = 3  # cells in an entry's row; a total's row has two


def figure_row(line: str) -> list[str] | None:
    """A list line's cells (name, maybe a day, then the amount), or None if it isn't one."""
    cells = [cell.strip() for cell in line.split("|")]
    if 2 <= len(cells) <= NAME_DAY_AMOUNT and all(cells) and AMOUNT_CELL.match(cells[-1]):
        return [*cells[:-1], cells[-1].replace(" ", "")]
    match = AMOUNT_LINE.match(line)
    if match is None:
        return None
    return [match["label"], match["amount"].replace(" ", "")]


def has_days(rows: list[list[str]]) -> bool:
    return any(len(row) == NAME_DAY_AMOUNT for row in rows)


def laid_out(rows: list[list[str]], header: list[str] | None) -> str:
    """The block: the header (if any) and rows, amounts on the right, long names wrapped."""
    if not rows:
        return ""
    rows = _with_same_columns(rows)
    is_amount = _amount_columns(rows)
    shown = [header, *rows] if header else rows
    name_width = _name_width(shown)
    screen_lines: list[list[str]] = []
    for row in shown:
        screen_lines += _screen_lines(row, name_width)
    widths = [max(_width(line[column]) for line in screen_lines) for column in range(len(rows[0]))]
    return "\n".join(_line(line, widths, is_amount) for line in screen_lines)


def _with_same_columns(rows: list[list[str]]) -> list[list[str]]:
    """A row without a day gets an empty one, so every amount stays in the last column."""
    columns = max(len(row) for row in rows)
    return [row[:-1] + [""] * (columns - len(row)) + row[-1:] for row in rows]


def _amount_columns(rows: list[list[str]]) -> list[bool]:
    columns = len(rows[0])
    return [all(AMOUNT_CELL.match(row[column]) for row in rows) for column in range(columns)]


def _name_width(rows: list[list[str]]) -> int:
    """What the first column may take: the block's width less the other columns and gaps."""
    others = sum(max(_width(row[column]) for row in rows) for column in range(1, len(rows[0])))
    room = BLOCK_WIDTH - others - len(COLUMN_GAP) * (len(rows[0]) - 1)
    longest_name = max(_width(row[0]) for row in rows)
    return min(longest_name, max(MIN_NAME_WIDTH, room))


def _screen_lines(row: list[str], name_width: int) -> list[list[str]]:
    """One row as the lines it takes on screen: the name wraps, the rest stays on line one."""
    name_lines = _wrapped(row[0], name_width)
    lines = [[name_lines[0], *row[1:]]]
    for more in name_lines[1:]:
        lines.append([more] + [""] * (len(row) - 1))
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


def _line(cells: list[str], widths: list[int], is_amount: list[bool]) -> str:
    padded: list[str] = []
    for cell, width, is_right in zip(cells, widths, is_amount, strict=True):
        padding = " " * (width - _width(cell))
        padded.append(padding + cell if is_right else cell + padding)
    return COLUMN_GAP.join(padded).rstrip()


def _width(text: str) -> int:
    """Columns on screen: Japanese and other wide characters take two."""
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)
