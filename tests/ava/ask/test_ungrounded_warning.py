"""The warning under an answer that fails the grounding check: from Yosan, in the answer's
own language (D41), so an Indonesian or Japanese answer isn't followed by English."""

import pytest

from ava.ask.grounding import ungrounded_warning


@pytest.mark.parametrize(
    ("answer", "starts"),
    [
        ("You spent Rp57.000 on coffee this month, across four entries.", "⚠️ Yosan couldn't"),
        ("Kamu menghabiskan Rp57.000 untuk kopi bulan ini, dari empat catatan.", "⚠️ Yosan tidak"),
        ("今月のコーヒー代は合計で5万7千ルピアでした。四件の記録からです。", "⚠️ Yosan は"),
    ],
)
def test_the_warning_speaks_the_answers_language(answer: str, starts: str) -> None:
    assert ungrounded_warning(answer).strip().startswith(starts)


def test_a_short_answer_gets_the_english_warning() -> None:
    assert "couldn't tie" in ungrounded_warning("Rp57.000")


def test_the_warning_never_says_ava() -> None:
    for answer in (
        "Coffee cost Rp57.000 this month in total.",
        "Kopi bulan ini habis Rp57.000 total.",
    ):
        assert "Ava" not in ungrounded_warning(answer)
