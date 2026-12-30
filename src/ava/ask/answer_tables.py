"""The entries table filled in by Yosan, so the model doesn't spend tokens writing it.

The model writes one line, `[[entries]]`, where a list of entries belongs; this fills it
in from the entries its searches returned in this answer, one line each:

    - Fore | 3 Dec | Rp38.000 [entry:<id>]

with the year after the day ("3 Dec 2025") for an entry from another year, so an answer
about last year says so. The month is in the answer's language ("3 Des" in Indonesian), from
ava/month_names.py; the bot reads either back (bot/formatting.py).

That is the list the Telegram bot lays out as its Entry / Date / Amount block
(bot/figures.py). The citations are real, so the grounding check passes, and the answer
kept, cached and judged is the filled-in one. The marker is held back while it streams
in, so no reader ever sees a half-written "[[entr".
"""

from datetime import date

from ava.month_names import SHORT_MONTHS, TwelveMonths

TABLE_MARKER = "[[entries]]"
MAX_TABLE_ROWS = 10  # newest first; past this, a line says how many more were found


def table_months(language: str) -> TwelveMonths:
    """The months an entries table writes: Indonesian, or English for any other language.
    Japanese writes months as numbers, which "3 12" can't show, so it keeps English."""
    return SHORT_MONTHS["id"] if language == "id" else SHORT_MONTHS["en"]


class TableFiller:
    """Fills each `[[entries]]` in a streamed answer, piece by piece."""

    def __init__(
        self, rows: list[dict[str, object]], language: str, today: date | None = None
    ) -> None:
        self.rows = rows  # the deps' pulled rows: filled in as the tools run
        self.months = table_months(language)
        self.this_year = (today or date.today()).year
        self.held = ""

    def feed(self, delta: str) -> str:
        """What can be sent now; a possible start of the marker waits for the next piece."""
        text = (self.held + delta).replace(TABLE_MARKER, self._table())
        kept = _marker_start_at_end(text)
        self.held = text[len(text) - kept :] if kept else ""
        return text[: len(text) - kept]

    def finish(self) -> str:
        """The rest at the end of the answer: a marker cut short stays as written."""
        rest, self.held = self.held, ""
        return rest

    def _table(self) -> str:
        unique = _without_repeats(self.rows)
        lines = [_table_line(row, self.this_year, self.months) for row in unique[:MAX_TABLE_ROWS]]
        table = "\n".join(lines)
        if len(unique) > MAX_TABLE_ROWS:
            # Its own paragraph: a line without an amount would stop the list being figures.
            table += f"\n\n(+{len(unique) - MAX_TABLE_ROWS} more)"
        return table


def _marker_start_at_end(text: str) -> int:
    """How many characters at the end could be the start of the marker."""
    for length in range(min(len(TABLE_MARKER) - 1, len(text)), 0, -1):
        if TABLE_MARKER.startswith(text[-length:]):
            return length
    return 0


def _without_repeats(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Two searches can return the same entry; it is listed once, in the order found."""
    seen: set[str] = set()
    unique: list[dict[str, object]] = []
    for row in rows:
        entry_id = str(row["entry_id"])
        if entry_id not in seen:
            seen.add(entry_id)
            unique.append(row)
    return unique


def _table_line(row: dict[str, object], this_year: int, months: TwelveMonths) -> str:
    day = date.fromisoformat(str(row["occurred_on"])[:10])
    amount = money(int(str(row["amount_minor"])), str(row.get("currency") or "IDR"))
    when = f"{day.day} {months[day.month - 1]}"
    if day.year != this_year:
        when += f" {day.year}"
    return f"- {row['transaction_name']} | {when} | {amount} [entry:{row['entry_id']}]"


def money(amount_minor: int, currency: str) -> str:
    """As the rules ask the model to write it, and graders.py reads: Rp35.000, ¥1,200."""
    if currency == "JPY":
        return f"¥{amount_minor:,}"
    return "Rp" + f"{amount_minor:,}".replace(",", ".")


def fill_table(written: str, rows: list[dict[str, object]], today: date, language: str) -> str:
    """A whole answer code wrote, with its entries table filled in from `rows`."""
    filler = TableFiller(rows, language, today)
    return filler.feed(written) + filler.finish()
