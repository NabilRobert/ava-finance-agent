"""The shapes text and ids take on their way into Ava, so bad input is a 422, not a 500.

Postgres refuses a NUL character (\\u0000) in text and an integer past bigint; both used to
reach it and come back as a bare 500. Names are trimmed, so one made of spaces is refused
like an empty one. Free text (a message, a question) has NULs dropped instead: the person
meant the rest of it.
"""

import unicodedata
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints

from ava.request.sensitive_names import refuse_sensitive_name

BIGINT_MAX = 2**63 - 1  # Postgres bigint, the type of every id and amount column
INTEGER_MAX = 2**31 - 1  # Postgres integer, the type of a notice's version
MAX_IDEMPOTENCY_KEY_CHARS = 200  # idempotency_keys.idempotency_key is String(200)
MAX_ENTRY_NAME_CHARS = 200  # also what the bot checks before sending a new name
MAX_HOLDING_NAME_CHARS = 200  # AS3
MAX_HOLDING_DESCRIPTION_CHARS = 500  # holdings.description (the A6 design)
# The days a date sent to Ava may name. Past 2100 a yearly rate's growth outgrows the
# worth's sums (worth.py: WORKING_DIGITS), and asyncpg stores 0001-01-01 as -infinity.
FIRST_DAY = date(1900, 1, 1)
LAST_DAY = date(2100, 12, 31)


def _refuse_nul(text: str) -> str:
    if "\x00" in text:
        raise ValueError("text can't contain a NUL character (\\u0000)")
    return text


def refuse_nul_or_invisible(text: str) -> str:
    """Text written for someone to read: a report, the page it came from, an admin's note or
    reply (bugs 259, 260). A NUL can't be stored, and a text made only of invisible
    characters (a zero-width space, a word joiner) would reach the person as nothing."""
    _refuse_nul(text)
    if text and all(char.isspace() or unicodedata.category(char) == "Cf" for char in text):
        raise ValueError("text can't be made only of invisible characters")
    return text


def _drop_nul(value: object) -> object:
    return value.replace("\x00", "") if isinstance(value, str) else value


def _trimmed(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


# A name kept as typed: an entry's, a category's, a person's, a business's or a holding's.
# An entry's never keeps a card or account number (bug 124, sensitive_names.py). That check
# is a before-validator, so it runs first: a too-long name with a card number is refused
# for the number, never echoed back in a length error (bug hunt 115).
EntryName = Annotated[
    str,
    _trimmed(MAX_ENTRY_NAME_CHARS),
    AfterValidator(_refuse_nul),
    BeforeValidator(refuse_sensitive_name),
]
CategoryName = Annotated[str, _trimmed(40), AfterValidator(_refuse_nul)]
PersonName = Annotated[str, _trimmed(200), AfterValidator(_refuse_nul)]
BusinessName = Annotated[str, _trimmed(100), AfterValidator(_refuse_nul)]
HoldingName = Annotated[str, _trimmed(MAX_HOLDING_NAME_CHARS), AfterValidator(_refuse_nul)]
# A holding's own note, "Keterangan" (A6): trimmed like a name, only longer.
HoldingDescription = Annotated[
    str, _trimmed(MAX_HOLDING_DESCRIPTION_CHARS), AfterValidator(_refuse_nul)
]
Username = Annotated[str, Field(max_length=64), AfterValidator(_refuse_nul)]

# A whole message or question; its length is checked by the model that uses it.
FreeText = Annotated[str, BeforeValidator(_drop_nul)]

TelegramUserId = Annotated[int, Field(gt=0, le=BIGINT_MAX)]
NoticeVersion = Annotated[int, Field(gt=0, le=INTEGER_MAX)]

# A day an entry, a holding or a worth is for.
BoundedDay = Annotated[date, Field(ge=FIRST_DAY, le=LAST_DAY)]
