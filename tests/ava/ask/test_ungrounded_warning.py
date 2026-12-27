"""The warning under an answer that isn't tied to the entries: from Yosan, in the question's
language (D122), so an Indonesian question answered with a bare "Rp6.500.000" isn't followed
by English (bug 144)."""

import pytest

from ava.ask.grounding import UNGROUNDED_WARNINGS, ungrounded_warning


@pytest.mark.parametrize(
    ("language", "starts"),
    [("en", "⚠️ Yosan couldn't"), ("id", "⚠️ Yosan tidak"), ("ja", "⚠️ Yosan は")],
)
def test_the_warning_speaks_the_question_s_language(language: str, starts: str) -> None:
    assert ungrounded_warning(language).strip().startswith(starts)


def test_the_warning_never_says_ava() -> None:
    assert not any("Ava" in warning for warning in UNGROUNDED_WARNINGS.values())
