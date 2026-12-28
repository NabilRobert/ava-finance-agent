"""Whether a message the parser found a number in is a plain money question (D125) instead,
so it is asked, not drafted (bug hunt 158).

"3 pengeluaran terbesar bulan ini" holds a 3, and the parser alone would offer Rp3 or
Rp3.000. D125's reader knows every word of it, so it's the biggest-3 question.

One shape the reader takes is no question here: a category and a bare year, nothing else
("parkir 2000", "makan 2025"). Ask reads it as that category in that year, but 2000 is an
everyday amount for parking, and ¥2,025 an ordinary lunch, so as a message it stays an
entry the person confirms. A month, a count, a measure or a question word beside the year
("tagihan desember 2025", "pengeluaran 2025", "berapa makan 2025") makes it a question.
"""

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_reader import Asked, read_plain
from ava.ask.plain_tokens import Role, Token, lexicon_with, tokens_of
from ava.entries.custom_categories import custom_names
from ava.metadata.vocabulary import EntryDirection
from ava.request.gates import Admission
from ava.request.owners import owner_now, owner_of

# The roles of "parkir 2000" and "food in 2025": a thing bought and a number, which an
# entry has too. Any other role is something only a question has.
ENTRY_LIKE_ROLES: frozenset[Role] = frozenset({"category", "year", "filler"})


async def is_plain_question(connection: AsyncConnection, admission: Admission, text: str) -> bool:
    """True when the text is a plain question, read with the owner's own categories
    ("3 jajan terbesar bulan ini") and their today (the period must be one it can read)."""
    owner = owner_of(admission)
    spending = await custom_names(connection, owner, EntryDirection.SPENDING)
    income = await custom_names(connection, owner, EntryDirection.INCOME)
    today = (await owner_now(connection, admission.user_id)).date()
    is_business = admission.business_id is not None
    asked = Asked(
        today, [*spending, *income], is_business=is_business, own_income_categories=income
    )
    return reads_as_question(text, asked)


def reads_as_question(text: str, asked: Asked) -> bool:
    """The draft step's reading: D125's, less a category with only a bare year."""
    tokens = tokens_of(text, lexicon_with(asked.own_categories))
    if tokens is None or _is_category_and_bare_year(tokens):
        return False
    return read_plain(text, asked) is not None


def _is_category_and_bare_year(tokens: list[Token]) -> bool:
    roles = {token.role for token in tokens}
    return {"category", "year"} <= roles and roles <= ENTRY_LIKE_ROLES
