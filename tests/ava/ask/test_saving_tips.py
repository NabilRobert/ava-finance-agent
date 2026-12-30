"""Which messages get the saving tips (D156 part 2, ask/saving_tips.py): one asking how to
save or what to cut. A goal, an amount, a date or any other word in the ask, and the model
answers as before; words around the ask are in test_saving_tips_wordings.py. Every message is
made up."""

import pytest

from ava.ask.router import route_question
from ava.ask.saving_tips import asks_for_saving_tips
from ava.metadata.vocabulary import Route

ASKS_FOR_TIPS = [
    "gimana biar hemat",
    "Gimana biar hemat?",
    "aku harus kurangin apa",
    "saran biar ga boros",
    "gimana caranya biar ga boros ya",
    "pengeluaran apa yang harus dikurangi",
    "tips hemat dong",
    "cara hemat",
    "how can i save more",
    "what should i cut back on",
    "any tips to spend less",
]
NOT_FOR_TIPS = [
    "tips hemat baterai",  # no money question at all
    "biar bisa nabung 5jt buat nikah",  # a goal and an amount: the model's
    "gimana biar hemat bulan depan",  # a date
    "gimana biar hemat buat liburan",
    "kenapa aku boros",  # why-by-code's (D156)
    "habis ke mana",
    "hemat",  # asks nothing
    "gimana dong",  # asks, but not about saving
    "aku boros ga",
    "Kenapa sahamku turun, jual aja?",
    "how do i save a file",
]


@pytest.mark.parametrize("message", ASKS_FOR_TIPS)
@pytest.mark.parametrize("has_earlier_turns", [False, True])
def test_a_whole_ask_for_saving_tips_is_routed_to_them(
    message: str, has_earlier_turns: bool
) -> None:
    assert route_question(message, has_earlier_turns, ()).route == Route.SAVING_TIPS


@pytest.mark.parametrize("message", NOT_FOR_TIPS)
def test_anything_more_than_the_ask_is_never_given_tips(message: str) -> None:
    assert not asks_for_saving_tips(message)
    assert route_question(message, False, ()).route != Route.SAVING_TIPS
