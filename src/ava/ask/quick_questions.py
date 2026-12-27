"""The three quick questions under an answer (D125): this month's spending, what is left,
and spending by category. One table for every front end.

Telegram shows each as a button under an answer, beside 👍 and 👎 (bot/answers.py); WhatsApp
has no working buttons, so each is a typed word there (whatsapp/words.py, with spellings
from parsing/typed_words.py), listed in its help. Tapped or typed, the question asked is
the one here, in the person's language, and it is a plain question (ask/plain_reader.py),
so code answers it with no model.
"""

from dataclasses import dataclass
from typing import Final, Literal

from ava.parsing.typed_words import WordLanguage

type QuickKind = Literal["this_month", "left", "by_category"]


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
