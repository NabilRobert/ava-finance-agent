"""D125: every quick question, tapped or typed, is one code reads with no model."""

from datetime import date

import pytest

from ava.ask.plain_reader import Asked, read_plain
from ava.ask.quick_questions import QUICK_QUESTIONS, QuickQuestion

EVERY_QUICK_QUESTION = [
    quick for per_language in QUICK_QUESTIONS.values() for quick in per_language.values()
]


@pytest.mark.parametrize("quick", EVERY_QUICK_QUESTION, ids=lambda quick: quick.question)
def test_every_quick_question_is_a_plain_question(quick: QuickQuestion) -> None:
    assert read_plain(quick.question, Asked(date(2026, 12, 27))) is not None


def test_each_quick_question_is_in_every_language() -> None:
    for per_language in QUICK_QUESTIONS.values():
        assert set(per_language) == {"id", "en", "ja"}
