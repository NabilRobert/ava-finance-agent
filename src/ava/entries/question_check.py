"""Whether a message the parser found a number in is a plain money question (D125) instead,
so it is asked, not drafted (bug hunt 158).

"3 pengeluaran terbesar bulan ini" holds a 3, and the parser alone would offer Rp3 or
Rp3.000. D125's reader knows every word of it, so it's the biggest-3 question. No entry in
the parser's dev corpus reads as a plain question: an amount like "25rb" is no word the reader
knows, so a real entry never gets that far.
"""

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_reader import Asked, read_plain
from ava.entries.custom_categories import custom_names
from ava.metadata.vocabulary import EntryDirection
from ava.request.gates import Admission
from ava.request.owners import owner_now, owner_of


async def is_plain_question(connection: AsyncConnection, admission: Admission, text: str) -> bool:
    """True when D125's reader reads the text as a question, with the owner's own categories
    ("3 jajan terbesar bulan ini") and their today (the period must be one it can read)."""
    owner = owner_of(admission)
    spending = await custom_names(connection, owner, EntryDirection.SPENDING)
    income = await custom_names(connection, owner, EntryDirection.INCOME)
    today = (await owner_now(connection, admission.user_id)).date()
    is_business = admission.business_id is not None
    asked = Asked(
        today, [*spending, *income], is_business=is_business, own_income_categories=income
    )
    return read_plain(text, asked) is not None
