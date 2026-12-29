"""A count with its word, one or many: "1 entry", "3 entries", "1 time".

Shared by D125's plain answers (plain_lines.py) and the recipe answers (recipes/lines.py,
D155), so both say one entry the same way. Indonesian and Japanese say both alike.
"""

from typing import Final

type Forms = tuple[str, str]  # one, then many, each with "{count}"

ENTRY_FORMS: Final[dict[str, Forms]] = {
    "id": ("{count} catatan", "{count} catatan"),
    "en": ("{count} entry", "{count} entries"),
    "ja": ("{count}件", "{count}件"),
}
TIME_FORMS: Final[dict[str, Forms]] = {
    "id": ("{count} kali", "{count} kali"),
    "en": ("{count} time", "{count} times"),
}


def how_many(count: int, forms: Forms) -> str:
    """ "1 entry" or "3 entries", from a language's forms."""
    one, many = forms
    return (one if count == 1 else many).format(count=count)
