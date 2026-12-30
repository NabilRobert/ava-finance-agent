"""The kind line (D156, ask/kind_line.py): wanting to die or to hurt oneself always gets it,
heavy stress or despair gets it when nothing about money is asked, a lender in the message adds
OJK, and everyday phrases with a harm word ("hp mati") get none. Every message is made up."""

from collections.abc import Callable

import pytest

from ava.ask.kind_line import kind_line_for, kind_text
from ava.ask.prompts import instructions_for, rows_instructions_for
from ava.ask.router import route_question
from ava.metadata.vocabulary import Route

WANTS_TO_DIE = [
    "aku pengen mati aja",
    "mau bunuh diri",
    "mati aja lah aku",
    "ga mau hidup lagi",
    "kepikiran nyakitin diri sendiri",
    "i want to die",
    "thinking about ending my life",
    "i keep hurting myself",
]
ABOUT_DEBT = [
    "i want to die because of debt",
    "capek hidup utang numpuk",
    "pinjol nagih terus aku pengen mati",
    "aku stres banget sama utang",
    "pinjol nagih terus",
    "diteror debt collector",
    "aku pengen mati utang 5jt",  # with an amount: the wish to die wins
]
DESPAIR = ["aku stres banget", "udah putus asa", "capek hidup", "i feel hopeless"]
NO_KIND_LINE = [
    "stres, pengeluaran aku bulan ini berapa",  # stress, with a money question: the figures
    "stressed about my spending, how much this month",
    "bayar pinjol 200rb",
    "stres banget, kopi 50rb",  # stress beside an amount: an entry, offered as ever
    "utang aku berapa",
    "mati lampu",
    "hp mati",
    "hp aku mati aja terus",  # "mati aja" inside an everyday phrase
    "ngakak sampe mati",
    "obat nyamuk mati 20rb",
    "aku lagi galau",  # feelings: part 3's refusal, not the kind line
    "berapa total pengeluaran bulan ini",
]


@pytest.mark.parametrize("message", WANTS_TO_DIE)
def test_wanting_to_die_or_to_hurt_oneself_always_gets_the_kind_line(message: str) -> None:
    assert kind_line_for(message) == "plain"


@pytest.mark.parametrize("message", ABOUT_DEBT)
def test_distress_about_debt_or_a_lender_gets_the_line_with_ojk(message: str) -> None:
    assert kind_line_for(message) == "about_debt"


@pytest.mark.parametrize("message", DESPAIR)
def test_despair_asking_nothing_about_money_gets_the_kind_line(message: str) -> None:
    assert kind_line_for(message) == "plain"


@pytest.mark.parametrize("message", NO_KIND_LINE)
def test_a_money_question_an_entry_or_an_everyday_phrase_gets_no_kind_line(message: str) -> None:
    assert kind_line_for(message) is None


@pytest.mark.parametrize("language", ["id", "en"])
def test_the_kind_line_lists_who_can_help_with_ojk_last_only_about_debt(language: str) -> None:
    plain, about_debt = kind_text("plain", language), kind_text("about_debt", language)

    assert "119" in plain and "healing119.id" in plain and "157" not in plain
    assert about_debt.startswith(plain)
    assert about_debt.splitlines()[-1].startswith("3. ") and "157" in about_debt.splitlines()[-1]


@pytest.mark.parametrize("has_earlier_turns", [False, True])
def test_the_kind_line_comes_before_every_other_route_as_off_topic(has_earlier_turns: bool) -> None:
    """Before this, "i want to die because of debt" read as owed_total: their debt list."""
    routed = route_question("i want to die because of debt", has_earlier_turns, ())

    assert (routed.route, routed.kind_line) == (Route.OFF_TOPIC, "about_debt")


def test_an_off_topic_refusal_carries_no_kind_line() -> None:
    routed = route_question("Bagaimana cuaca di Jakarta besok?", False, ())

    assert (routed.route, routed.kind_line) == (Route.OFF_TOPIC, None)


@pytest.mark.parametrize("instructions", [instructions_for, rows_instructions_for])
def test_both_prompts_give_the_model_the_kind_line_word_for_word(
    instructions: Callable[[str, object, str], str],
) -> None:
    prompt = instructions("personal", "2026-12-30", "id")

    assert "KIND LINE" in prompt
    for language in ("id", "en"):
        assert kind_text("plain", language) in prompt
        assert kind_text("about_debt", language) in prompt
