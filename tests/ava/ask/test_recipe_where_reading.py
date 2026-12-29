"""Reading "kenapa aku boros?" and its family (D155) on a generated grid: ways to ask why,
words that spending rose, tails, money words and "bulan ini", Indonesian first. A name, a
category, another period, any other changer, or a yes/no question after an earlier turn
leaves it to the AI."""

from datetime import date
from itertools import product
from typing import Final

from ava.ask.recipes.checks import checked
from ava.ask.recipes.reading import RecipeAsked, read_recipes
from ava.ask.recipes.reading_where import is_where_went

ASKED: Final = RecipeAsked(date(2026, 12, 15))
AFTER_A_TURN: Final = RecipeAsked(date(2026, 12, 15), has_earlier_turns=True)
SHOWN_FAILURES: Final = 20
ID_WHY: Final = ("kenapa", "knp", "kok", "mengapa", "napa")
ID_ROSE: Final = (
    "aku boros", "boros banget", "pengeluaranku naik", "pengeluaran naik", "boros",
    "aku lebih boros", "pengeluaran membengkak",
    "boros bgt", "aku boros bngt", "boros bgtt",  # chat short forms of "banget"
)  # fmt: skip
ID_ENDINGS: Final = ("", " sih", " ya", "?", " bulan ini", " bulan ini?")
ID_WHERE: Final = (
    "habis ke mana", "uangku habis kemana", "duit habis ke mana aja", "uang abis kemana",
    "duitku larinya ke mana", "habis buat apa aja", "pengeluaran buat apa aja",
)  # fmt: skip
ID_YES_NO: Final = ("lebih boros ga", "aku boros ga sih", "lebih boros gak", "aku lebih boros ga")
EN_WHY: Final = ("why am i", "how come i am", "why")
EN_ROSE: Final = ("spending so much", "spending too much", "overspending")
EN_WHERE: Final = ("where did the money go", "where did it all go", "where did it go")
EN_ENDINGS: Final = ("", "?", " this month", " this month?")
TURNED: Final = (
    "kenapa kopi naik", "kenapa makan naik", "kenapa aku boros bulan lalu",
    "habis ke mana bulan lalu", "habis ke mana minggu ini", "kenapa aku boros tanpa kopi",
    "kenapa aku boros di grab", "kenapa aku ga boros", "kenapa", "habis berapa",
    "kenapa pemasukan naik", "kenapa gaji naik", "why is coffee up", "where did coffee go",
    "kenapa aku boros dibanding bulan lalu", "berapa kopi bulan ini", "boros ga kopi",
    "kenapa kalo aku boros", "aku ga boros", "what did i spend on coffee",
    "naik ga?", "lebih banyak ga", "turun ga",  # risen, but what? no spending word or why
    "what did i spend on coffee this week",
    # Last month as what is asked, not as the base of a spending comparison (bug 215).
    "boros bulan lalu", "kenapa boros bulan lalu", "lebih boros dari minggu lalu",
    "kopi lebih boros dari bulan lalu", "pengeluaran lebih banyak dari bulan lalu ga",
    "lebih boros berapa persen dari bulan lalu", "bulan lalu lebih boros ga",
    "apa bulan lalu aku lebih boros", "last month did i spend more",
)  # fmt: skip
# "More than last month?" with no subject: last month is the base the answer uses (bug 215).
MORE_THAN_LAST_MONTH: Final = (
    "apa aku lebih boros dari bulan kemarin", "lebih boros ga dibanding bulan lalu",
    "lebih boros ga dr bulan lalu", "bulan ini lebih boros ga dibanding bulan lalu",
    "did i spend more than last month", "am i spending more than last month?",
)  # fmt: skip


def _questions() -> list[str]:
    asked = [f"{why} {rose}{end}" for why, rose, end in product(ID_WHY, ID_ROSE, ID_ENDINGS)]
    asked += [f"{where}{end}" for where, end in product(ID_WHERE, ID_ENDINGS)]
    asked += [f"{yes_no}{end}" for yes_no, end in product(ID_YES_NO, ID_ENDINGS)]
    asked += [f"{why} {rose}{end}" for why, rose, end in product(EN_WHY, EN_ROSE, EN_ENDINGS)]
    asked += [f"{where}{end}" for where, end in product(EN_WHERE, EN_ENDINGS)]
    return asked


def test_every_way_to_ask_where_the_money_went_is_read() -> None:
    questions = _questions()
    failures = [question for question in questions if not is_where_went(question, ASKED)]

    assert len(questions) > 300
    assert failures == [], failures[:SHOWN_FAILURES]


def test_a_question_about_anything_more_goes_to_the_ai() -> None:
    failures = [question for question in TURNED if is_where_went(question, ASKED)]

    assert failures == [], failures


def test_after_an_earlier_turn_only_where_or_why_is_read() -> None:
    # "lebih boros ga?" after "kopi bulan ini" may ask about the coffee.
    assert not is_where_went("lebih boros ga?", AFTER_A_TURN)
    assert is_where_went("kenapa aku boros?", AFTER_A_TURN)
    assert is_where_went("habis ke mana?", AFTER_A_TURN)


def test_a_total_that_starts_like_a_where_question_is_still_read_as_a_total() -> None:
    found = checked(read_recipes("What did I spend on coffee this week?", ASKED))

    assert [reading.names for reading in found] == [("coffee",)]


def test_more_than_last_month_with_no_subject_is_read_as_where_it_went() -> None:
    failures = [question for question in MORE_THAN_LAST_MONTH if not is_where_went(question, ASKED)]

    assert failures == [], failures
