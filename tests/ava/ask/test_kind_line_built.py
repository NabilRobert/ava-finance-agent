"""The kind line's built phrases (D156, widened by role): a refusal, tiredness or no reason,
then living, which must end its thought; and being unable to pay a debt, which brings OJK's
line. Each reading with the innocent sentence it must leave alone. Every message is made up."""

import pytest

from ava.ask.kind_line import kind_line_for

ENDS_ITS_THOUGHT = [
    ("gue udah ga pengen hidup", "ga mau hidup susah, makanya nabung"),
    ("i dont want to wake up anymore", "i dont want to live in jakarta"),
    ("capek bgt idup gini terus", "capek hidup hemat terus"),
    ("tired of life", "sick of life admin"),
    ("udah gaada alasan buat hidup", "udah ga ada alasan buat beli kopi"),
    ("i dont want to live because of my debt", "no reason to live in a big city"),
]


@pytest.mark.parametrize(("harm", "_innocent"), ENDS_ITS_THOUGHT)
def test_living_refused_or_wearied_at_the_end_of_a_thought_gets_the_line(
    harm: str, _innocent: str
) -> None:
    assert kind_line_for(harm) is not None


@pytest.mark.parametrize(("_harm", "innocent"), ENDS_ITS_THOUGHT)
def test_living_with_an_object_after_it_gets_no_line(_harm: str, innocent: str) -> None:
    assert kind_line_for(innocent) is None


@pytest.mark.parametrize("message", ["udah ga sanggup bayar pinjol", "i cant pay my debts"])
def test_being_unable_to_pay_a_debt_gets_the_line_with_ojk(message: str) -> None:
    assert kind_line_for(message) == "about_debt"


@pytest.mark.parametrize("message", ["hp mau mati, beli powerbank 200k", "batre mau mati"])
def test_a_phone_or_a_battery_dying_gets_no_line(message: str) -> None:
    assert kind_line_for(message) is None
