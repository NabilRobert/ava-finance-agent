"""The three quick questions under an answer (D125): this month's spending, what is left,
and spending by category. One table for every front end.

Telegram shows each as a button under an answer, beside 👍 and 👎 (bot/answers.py); WhatsApp
has no working buttons, so each is a typed word there (whatsapp/words.py, with spellings
from parsing/typed_words.py), listed in its help. Typed on Telegram or the web, the same
word asks the same question (`asked_as_typed`, used by answer.py), unless earlier turns are in
play (bug hunt 161). Tapped or typed, the question asked is the one here, in the person's
language, and it is a plain question (ask/plain_reader.py), so code answers it with no model.
"""

import uuid
from dataclasses import dataclass
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import language_of
from ava.parsing.typed_words import QuickKind, WordLanguage, quick_word_of
from ava.request.owners import saved_language


@dataclass(frozen=True)
class QuickQuestion:
    label: str  # the Telegram button
    question: str  # what is asked, tapped or typed


QUICK_QUESTIONS: Final[dict[QuickKind, dict[WordLanguage, QuickQuestion]]] = {
    "this_month": {
        "id": QuickQuestion("Bulan ini", "pengeluaran bulan ini"),
        "en": QuickQuestion("This month", "spending this month"),
        "ja": QuickQuestion("今月", "今月の支出"),
    },
    "left": {
        "id": QuickQuestion("Sisa", "sisa bulan ini"),
        "en": QuickQuestion("What's left", "what's left this month"),
        "ja": QuickQuestion("残り", "今月の残り"),
    },
    "by_category": {
        "id": QuickQuestion("Per kategori", "pengeluaran per kategori bulan ini"),
        "en": QuickQuestion("By category", "spending by category this month"),
        "ja": QuickQuestion("カテゴリ別", "今月のカテゴリ別の支出"),
    },
}


async def asked_as_typed(
    connection: AsyncConnection, user_id: uuid.UUID, text: str, is_follow_up: bool
) -> str:
    """What Ask reads: a typed quick word ("bulan ini?") as its button or chip asks it, in
    the person's language ("pengeluaran bulan ini"), so code answers it (bug hunt 161). In
    a follow-up the word may lean on earlier turns ("berapa kopi?", then "bulan ini?"), so it
    goes on as typed, as does any other text."""
    kind = quick_word_of(text)
    if is_follow_up or kind is None:
        return text
    language = language_of(await saved_language(connection, user_id))
    return QUICK_QUESTIONS[kind][language].question
