"""The top of both tabs: the title rows beside the logo, and the update time.

Column A of rows 1 to 3 is the logo, a picture the tab carries from its template (design,
section 2), so the words start in column B and nothing here writes the picture.
"""

from zoneinfo import ZoneInfo

from ava.sheet.render.cells import (
    Cell,
    Request,
    area,
    background,
    placed,
    repeat,
    row_height,
    text_look,
    write,
)
from ava.sheet.render.palette import Palette
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import SheetWords

TITLE_COLUMN = 1  # B: column A holds the logo
TITLE_ROW_POINTS = (34, 22, 16)  # the title, the update time, a note: as the preview
TOP_ROWS = len(TITLE_ROW_POINTS)
TITLE_POINTS = 24
NOTE_POINTS = 9


def updated_line(view: SheetView, words: SheetWords) -> str:
    """'Diperbarui oleh Yosan: 14 Des 2026 10:32', in the person's own time zone (D43)."""
    local = view.updated_at.astimezone(ZoneInfo(view.time_zone))
    when = words.when.format(
        day=local.day,
        month=words.months[local.month - 1],
        year=local.year,
        time=local.strftime("%H:%M"),
    )
    return words.updated.format(when=when)


def top_requests(
    tab_id: int, palette: Palette, width: int, lines: tuple[str, ...]
) -> list[Request]:
    """The page colour behind rows 1 to 3, their heights, then the title, the update time
    and an optional note, one per row."""
    looks = (
        text_look(palette.ink, points=TITLE_POINTS, bold=True),
        text_look(palette.muted, italic=True),
        text_look(palette.muted, points=NOTE_POINTS),
    )
    requests = [repeat(area(tab_id, (0, TOP_ROWS), (0, width)), background(palette.page))]
    requests += [row_height(tab_id, row, points) for row, points in enumerate(TITLE_ROW_POINTS)]
    for row, (words, look) in enumerate(zip(lines, looks, strict=False)):
        requests.append(write(tab_id, row, TITLE_COLUMN, [[Cell(words)]]))
        title_cell = area(tab_id, (row, row + 1), (TITLE_COLUMN, TITLE_COLUMN + 1))
        requests.append(repeat(title_cell, look | placed()))
    return requests
