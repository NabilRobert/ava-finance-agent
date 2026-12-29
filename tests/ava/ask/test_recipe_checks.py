"""The recipe checker (D155) refuses a wrong combination before anything runs, saying why."""

from datetime import date

import pytest

from ava.ask.plain_periods import Period
from ava.ask.recipes.blocks import MAX_STEPS, Entries, Only, RecipeRefused, Step, Top, Total, check

DECEMBER = Period(date(2026, 12, 1), date(2026, 12, 29))
NAME = Only("name", ("grab",))


@pytest.mark.parametrize(
    ("recipe", "why"),
    [
        ((Total(),), "2 to 8 steps"),
        ((Total(), Entries(DECEMBER)), "starts by picking entries"),
        ((Entries(DECEMBER), NAME), "ends in a total or the top few"),
        ((Entries(DECEMBER), Total(), Total()), "only filters may come between"),
        ((Entries(DECEMBER), Entries(None), Total()), "only filters may come between"),
        ((Entries(DECEMBER), NAME, Only("name", ("gojek",)), Total()), "by name once"),
        ((Entries(DECEMBER), Only("name", ()), Total()), "every name kept must be named"),
        ((Entries(DECEMBER), Only("name", ("grab", " ")), Total()), "must be named"),
        ((Entries(DECEMBER), Only("category", ("Makan", "Transport")), Total()), "one category"),
        ((Entries(DECEMBER), Only("name", tuple("abcdef")), Total()), "at most 5 names"),
        ((Entries(DECEMBER), Top(0)), "the top few is 1 to 50"),
        ((Entries(DECEMBER), Top(51)), "the top few is 1 to 50"),
        ((Entries(DECEMBER), *[NAME] * MAX_STEPS, Total()), "2 to 8 steps"),
    ],
)
def test_a_wrong_recipe_is_refused_with_its_reason(recipe: tuple[Step, ...], why: str) -> None:
    with pytest.raises(RecipeRefused, match=why):
        check(recipe)


@pytest.mark.parametrize(
    "recipe",
    [
        (Entries(DECEMBER), Total()),
        (Entries(None, None), Only("category", ("Makan",)), NAME, Top(3)),
        (Entries(DECEMBER), Top(1, "newest")),
    ],
)
def test_a_recipe_of_known_blocks_in_order_passes(recipe: tuple[Step, ...]) -> None:
    check(recipe)
