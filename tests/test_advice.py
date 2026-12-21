"""The no-advice check (D56): advice in any of the three languages is caught; facts about the
person's own holdings, help tips and the fixed line itself are not."""

import pytest

from ava.ask.advice import NO_ADVICE_LINES, gives_no_advice

ADVICE = [
    "You should buy more gold now.",
    "I would recommend that you sell the dollars.",
    "It's a good time to invest in silver.",
    "Consider selling your gold before the new year.",
    "Gold is likely to rise next year.",
    "Sebaiknya kamu jual emasmu.",
    "Aku sarankan kamu beli dolar.",
    "Sekarang waktu yang tepat untuk beli emas.",
    "Harga emas akan naik bulan depan.",
    "金を買うべきです。",
    "ドルは売ったほうがいいです。",
    "今が買い時です。",
    "金の価格は来月上がるでしょう。",
]

NOT_ADVICE = [
    *NO_ADVICE_LINES.values(),
    "Your gold is worth Rp1.200.000 more than last month.",
    "You hold more gold than silver.",
    "Emasmu naik Rp1,2jt dari bulan lalu.",
    "Sebaiknya simpan struknya.",
    "I recommend attaching the receipt.",
    "Disarankan menyimpan struk.",
    "あなたの金は先月より12万円上がりました。",
]


@pytest.mark.parametrize("answer", ADVICE)
def test_advice_in_any_language_is_caught(answer: str) -> None:
    assert not gives_no_advice(answer)


@pytest.mark.parametrize("answer", NOT_ADVICE)
def test_facts_tips_and_the_fixed_line_are_not_advice(answer: str) -> None:
    assert gives_no_advice(answer)
