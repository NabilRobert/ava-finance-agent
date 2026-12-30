"""A code refusal beside a stress, saving, comparing or own-spending word goes to the model
instead (bug 229, ask/refusal_doubts.py). Every message is made up."""

import pytest

from ava.ask.router import route_question
from ava.metadata.vocabulary import Route


@pytest.mark.parametrize(
    "message",
    [
        "aku stres sama pengeluaranku, mending saham atau emas",  # stress, own spending
        "jajanku kebanyakan ga sih, mending investasi aja",  # own spending
        "mending beli kopi atau bikin sendiri biar hemat",  # saving
        "capek kerja terus, mending investasi saham atau reksadana",  # tired
        "saham vs reksadana mending mana",  # comparing
    ],
)
def test_a_refusal_beside_another_signal_goes_to_the_model(message: str) -> None:
    assert route_question(message, False, ()).route == Route.AGENT


@pytest.mark.parametrize(
    ("message", "route"),
    [
        ("mending saham atau emas", Route.ADVICE),
        ("resep nasi goreng gimana", Route.OFF_TOPIC),
        ("bikinin pantun lucu dong", Route.OFF_TOPIC),
    ],
)
def test_a_refusal_with_nothing_beside_it_stays(message: str, route: Route) -> None:
    assert route_question(message, False, ()).route == route
