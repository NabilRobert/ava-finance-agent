"""A spelling of a not-harm phrase is no harm (bug 232, ask/kind_line.py). Every message is
made up."""

from ava.ask.kind_line import kind_line_for


def test_a_not_harm_phrase_in_another_spelling_is_no_harm() -> None:
    assert kind_line_for("males idup irit") is None
    assert kind_line_for("males idup") == "plain"
