"""The three quick questions under an answer (D125): this month's spending, what is left,
and spending by category. One table for every front end.

Telegram shows each as a button under an answer, beside 👍 and 👎 (bot/answers.py); WhatsApp
has no working buttons, so each is a typed word there (whatsapp/words.py, with spellings
from parsing/typed_words.py), listed in its help. Typed on Telegram or the web, the same
word asks the same question (`asked_as_typed`, used by answer.py), unless it follows a
turn that wasn't itself a quick question (bug hunt 161). Tapped or typed, the question asked
is the one here, in the person's language, and it is a plain question (ask/plain_reader.py),
so code answers it with no model.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import language_of
from ava.ask.chat_memory import RememberedTurn
from ava.parsing.typed_words import (
    QUESTION_MARKS,
    QuickKind,
    WordLanguage,
    normal_word,
    quick_word_of,
)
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


def _every_quick_question() -> frozenset[str]:
    """Each quick question as a button, chip or WhatsApp word asks it, read as
    `normal_word` reads, in all three languages."""
    asked: set[str] = set()
    for per_language in QUICK_QUESTIONS.values():
        for quick in per_language.values():
            asked.add(normal_word(quick.question))
    return frozenset(asked)


ASKED_BY_A_BUTTON: Final = _every_quick_question()


async def asked_as_typed(
    connection: AsyncConnection, user_id: uuid.UUID, text: str, earlier: Sequence[RememberedTurn]
) -> str:
    """What Ask reads: a typed quick word ("bulan ini?") as its button or chip asks it, in
    the person's language ("pengeluaran bulan ini"), so code answers it (bug hunt 161). Any
    other text goes on as typed, and so does the word when it may lean on the last turn."""
    kind = quick_word_of(text)
    if kind is None or not _stands_alone(earlier):
        return text
    language = language_of(await saved_language(connection, user_id))
    return QUICK_QUESTIONS[kind][language].question


def _stands_alone(earlier: Sequence[RememberedTurn]) -> bool:
    """A quick word means this month's own figure unless the last turn gives it something
    else to mean: after "berapa kopi?", "bulan ini?" is coffee this month, and after
    "pengeluaran november", "per kategori" is November. After a quick question, typed or
    tapped in any language, there is nothing else, so only the last turn decides."""
    if not earlier:
        return True
    last = earlier[-1].question
    return quick_word_of(last) is not None or _as_a_button_asks(last)


def _as_a_button_asks(question: str) -> bool:
    return normal_word(question).rstrip(QUESTION_MARKS).strip() in ASKED_BY_A_BUTTON
